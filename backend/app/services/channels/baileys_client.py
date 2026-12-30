"""HTTP client for the optional, opt-in Node.js Baileys WhatsApp Web sidecar."""

from __future__ import annotations

from typing import Any

import httpx

from app.services.channels.base import OutboundMessage, SendResult

BAILEYS_RISK_DISCLAIMER = (
    "Unofficial WhatsApp Web automation via Baileys is opt-in and carries account-restriction "
    "or ban risk. Keep conservative rate limits or use zero-risk wa.me click-to-chat drafts."
)


class BaileysSidecarClient:
    """Talks to the localhost Node.js Baileys sidecar with X-Sidecar-Token auth."""

    channel_name = "whatsapp_baileys"

    def __init__(
        self,
        *,
        base_url: str = "http://127.0.0.1:3001",
        token: str = "",
        enabled: bool = False,
        timeout: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.enabled = enabled
        self.timeout = timeout
        self._transport = transport

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["X-Sidecar-Token"] = self.token
        return headers

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=self.timeout, transport=self._transport)

    def _disabled_status(self) -> dict[str, Any]:
        return {
            "enabled": False,
            "reachable": False,
            "state": "disabled",
            "paired_phone": None,
            "paired_name": None,
            "qr_available": False,
            "qr_data_url": None,
            "qr_expires_at": None,
            "rate_limits": None,
            "disclaimer": BAILEYS_RISK_DISCLAIMER,
            "last_error": None,
        }

    def _offline_status(self, error: str) -> dict[str, Any]:
        return {
            "enabled": True,
            "reachable": False,
            "state": "offline",
            "paired_phone": None,
            "paired_name": None,
            "qr_available": False,
            "qr_data_url": None,
            "qr_expires_at": None,
            "rate_limits": None,
            "disclaimer": BAILEYS_RISK_DISCLAIMER,
            "last_error": error,
        }

    async def health(self) -> dict[str, Any]:
        if not self.enabled:
            return {"ok": False, "enabled": False, "state": "disabled", "disclaimer": BAILEYS_RISK_DISCLAIMER}
        try:
            async with self._client() as client:
                resp = await client.get(f"{self.base_url}/health")
                resp.raise_for_status()
                return dict(resp.json())
        except Exception as exc:
            return {
                "ok": False,
                "enabled": True,
                "state": "offline",
                "error": str(exc),
                "disclaimer": BAILEYS_RISK_DISCLAIMER,
            }

    async def get_status(self, *, include_qr: bool = True) -> dict[str, Any]:
        if not self.enabled:
            return self._disabled_status()
        try:
            async with self._client() as client:
                status_resp = await client.get(
                    f"{self.base_url}/status",
                    headers=self._headers(),
                )
                status_resp.raise_for_status()
                data = dict(status_resp.json())
                qr_data: dict[str, Any] = {}
                if include_qr and data.get("state") in ("qr_ready", "connecting"):
                    qr_resp = await client.get(f"{self.base_url}/qr", headers=self._headers())
                    if qr_resp.status_code == 200:
                        qr_data = dict(qr_resp.json())
            return {
                "enabled": bool(data.get("enabled", True)),
                "reachable": True,
                "state": data.get("state", "disconnected"),
                "paired_phone": data.get("pairedPhone"),
                "paired_name": data.get("pairedName"),
                "qr_available": bool(qr_data.get("available", False)),
                "qr_data_url": qr_data.get("qrDataUrl"),
                "qr_expires_at": qr_data.get("expiresAt"),
                "rate_limits": data.get("rateLimits"),
                "disclaimer": data.get("disclaimer") or BAILEYS_RISK_DISCLAIMER,
                "last_error": data.get("lastError"),
            }
        except Exception as exc:
            return self._offline_status(f"Sidecar unreachable: {exc}")

    async def connect(self) -> dict[str, Any]:
        if not self.enabled:
            return {"ok": False, "state": "disabled", "error": "Baileys sidecar is disabled."}
        try:
            async with self._client() as client:
                resp = await client.post(f"{self.base_url}/connect", headers=self._headers())
                data = dict(resp.json()) if resp.content else {}
                return {"ok": resp.status_code < 400, "status_code": resp.status_code, **data}
        except Exception as exc:
            return {"ok": False, "state": "offline", "error": str(exc)}

    async def disconnect(self) -> dict[str, Any]:
        if not self.enabled:
            return {"ok": True, "state": "disabled"}
        try:
            async with self._client() as client:
                resp = await client.post(f"{self.base_url}/disconnect", headers=self._headers())
                data = dict(resp.json()) if resp.content else {}
                return {"ok": resp.status_code < 400, "status_code": resp.status_code, **data}
        except Exception as exc:
            return {"ok": False, "state": "offline", "error": str(exc)}

    async def send(self, message: OutboundMessage) -> SendResult:
        if not self.enabled:
            return SendResult(
                ok=False,
                channel=self.channel_name,
                status="failed",
                error="Baileys sidecar is disabled. Enable it in Settings or use wa.me click-to-chat.",
            )
        payload = {
            "to": message.to,
            "text": message.body,
            "leadId": message.lead_id,
            "messageId": message.message_id,
            "dryRun": message.dry_run,
        }
        try:
            async with self._client() as client:
                resp = await client.post(
                    f"{self.base_url}/send",
                    headers=self._headers(),
                    json=payload,
                )
                data = dict(resp.json()) if resp.content else {}
                if resp.status_code >= 400:
                    return SendResult(
                        ok=False,
                        channel=self.channel_name,
                        status="failed",
                        error=str(data.get("error") or f"Sidecar returned HTTP {resp.status_code}"),
                        metadata=data,
                    )
                return SendResult(
                    ok=bool(data.get("sent", True)),
                    channel=self.channel_name,
                    status="draft" if message.dry_run else "sent",
                    external_message_id=data.get("waMessageId"),
                    metadata=data,
                )
        except Exception as exc:
            return SendResult(
                ok=False,
                channel=self.channel_name,
                status="failed",
                error=f"Baileys sidecar offline: {exc}",
            )
