"""In-app SSE EventBus and outbound alert dispatcher (Dashboard, Telegram, Email)."""

from __future__ import annotations

import asyncio
import contextlib
import json
import smtplib
import ssl
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from email.message import EmailMessage
from typing import Any

import httpx

from app.repositories.base import RepositorySet
from app.security.crypto import SecretVault


class EventBus:
    """Lightweight asyncio fan-out broadcaster for Server-Sent Events (SSE)."""

    def __init__(self, max_queue_size: int = 100) -> None:
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()
        self._max_queue_size = max_queue_size

    @property
    def subscriber_count(self) -> int:
        return len(self._subscribers)

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=self._max_queue_size)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        self._subscribers.discard(queue)

    async def publish(self, event_type: str, data: dict[str, Any]) -> None:
        """Broadcast an event to all active SSE subscribers without blocking slow clients."""
        envelope = {
            "event": event_type,
            "data": data,
            "timestamp": datetime.now(UTC).isoformat(),
        }
        stale: list[asyncio.Queue[dict[str, Any]]] = []
        for queue in list(self._subscribers):
            if queue.full():
                with contextlib.suppress(asyncio.QueueEmpty):
                    queue.get_nowait()
            try:
                queue.put_nowait(envelope)
            except Exception:
                stale.append(queue)
        for queue in stale:
            self._subscribers.discard(queue)

    async def stream(
        self,
        *,
        heartbeat_seconds: float = 15.0,
    ) -> AsyncIterator[str]:
        """Yield SSE-formatted frames for a single client connection."""
        queue = self.subscribe()
        try:
            yield self._format_sse(
                "connected",
                {"status": "ok", "timestamp": datetime.now(UTC).isoformat()},
            )
            while True:
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=heartbeat_seconds)
                    yield self._format_sse(item["event"], item["data"])
                except TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            self.unsubscribe(queue)

    @staticmethod
    def _format_sse(event_type: str, data: dict[str, Any]) -> str:
        payload = json.dumps(data, ensure_ascii=False)
        return f"event: {event_type}\ndata: {payload}\n\n"


class AlertService:
    """Publishes real-time dashboard alerts via EventBus plus optional Telegram & SMTP Email."""

    def __init__(
        self,
        event_bus: EventBus,
        *,
        repos: RepositorySet | None = None,
        vault: SecretVault | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.event_bus = event_bus
        self.repos = repos
        self.vault = vault
        self._transport = transport

    async def emit_event(self, event_type: str, data: dict[str, Any]) -> None:
        await self.event_bus.publish(event_type, data)

    async def _decrypt_secret(self, key: str) -> str:
        if not self.repos or not self.vault:
            return ""
        stored = await self.repos.settings.get_secret_ciphertext(key)
        if not stored:
            return ""
        ciphertext, _ = stored
        try:
            return self.vault.decrypt(ciphertext).strip()
        except Exception:
            return ""

    async def send_telegram_alert(
        self,
        title: str,
        message: str,
        *,
        bot_token: str | None = None,
        chat_id: str | None = None,
    ) -> dict[str, Any]:
        token = (bot_token if bot_token is not None else await self._decrypt_secret("telegram_bot_token")).strip()
        target_chat = (chat_id if chat_id is not None else await self._decrypt_secret("telegram_chat_id")).strip()
        if not token or not target_chat:
            return {"ok": False, "skipped": True, "error": "Telegram bot token or chat ID not configured."}

        text = f"*{title}*\n{message}"
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        try:
            async with httpx.AsyncClient(timeout=10.0, transport=self._transport) as client:
                resp = await client.post(
                    url,
                    json={
                        "chat_id": target_chat,
                        "text": text,
                        "parse_mode": "Markdown",
                        "disable_web_page_preview": True,
                    },
                )
                data = resp.json() if resp.content else {}
                if resp.status_code >= 400 or not data.get("ok", True):
                    return {
                        "ok": False,
                        "error": str(data.get("description") or f"HTTP {resp.status_code}"),
                    }
                return {"ok": True, "channel": "telegram"}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def _send_email_sync(
        self,
        *,
        gmail_address: str,
        app_password: str,
        recipient: str,
        title: str,
        message: str,
    ) -> dict[str, Any]:
        if not (gmail_address and app_password and recipient):
            return {"ok": False, "skipped": True, "error": "Email alert SMTP credentials or recipient missing."}
        msg = EmailMessage()
        msg["From"] = gmail_address
        msg["To"] = recipient
        msg["Subject"] = f"[AI Executive Alert] {title}"
        msg.set_content(message)
        context = ssl.create_default_context()
        try:
            with smtplib.SMTP("smtp.gmail.com", 587, timeout=15.0) as smtp:
                smtp.ehlo()
                smtp.starttls(context=context)
                smtp.ehlo()
                smtp.login(gmail_address, app_password)
                smtp.send_message(msg)
            return {"ok": True, "channel": "email"}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    async def send_email_alert(
        self,
        title: str,
        message: str,
        *,
        recipient: str | None = None,
    ) -> dict[str, Any]:
        gmail_address = await self._decrypt_secret("gmail_address")
        app_password = await self._decrypt_secret("gmail_app_password")
        target = (recipient or "").strip()
        if not target and self.repos:
            target = str(await self.repos.settings.get("alerts_email_to", "") or "").strip()
        return await asyncio.to_thread(
            self._send_email_sync,
            gmail_address=gmail_address,
            app_password=app_password,
            recipient=target,
            title=title,
            message=message,
        )

    async def notify(
        self,
        title: str,
        message: str,
        *,
        severity: str = "info",
        metadata: dict[str, Any] | None = None,
        dispatch_external: bool = False,
    ) -> dict[str, Any]:
        """Publish alert to SSE EventBus, and optionally dispatch to Telegram/Email."""
        await self.event_bus.publish(
            "alert",
            {
                "title": title,
                "message": message,
                "severity": severity,
                "metadata": metadata or {},
            },
        )
        results: dict[str, Any] = {"sse": True}
        if dispatch_external and self.repos:
            if await self.repos.settings.get("alerts_telegram_enabled", False):
                results["telegram"] = await self.send_telegram_alert(title, message)
            if await self.repos.settings.get("alerts_email_enabled", False):
                results["email"] = await self.send_email_alert(title, message)
        return results

    async def test_alert(self, channel: str = "all") -> dict[str, Any]:
        """Send a test alert to requested channel(s): sse, telegram, email, or all."""
        title = "Test Alert"
        message = "This is a test alert from Zero-Cost AI Executive."
        results: dict[str, Any] = {}
        if channel in ("sse", "all"):
            await self.event_bus.publish(
                "alert",
                {"title": title, "message": message, "severity": "info", "metadata": {"test": True}},
            )
            results["sse"] = {"ok": True}
        if channel in ("telegram", "all"):
            results["telegram"] = await self.send_telegram_alert(title, message)
        if channel in ("email", "all"):
            results["email"] = await self.send_email_alert(title, message)
        return results
