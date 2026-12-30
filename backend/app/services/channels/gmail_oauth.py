"""Optional Gmail API OAuth 2.0 REST client (consent, token exchange, refresh, send, poll)."""

from __future__ import annotations

import base64
from email.message import EmailMessage
from email.utils import parseaddr
from typing import Any
from urllib.parse import urlencode

import httpx

from app.services.channels.base import InboundMessage, OutboundMessage, SendResult

GOOGLE_OAUTH_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_OAUTH_TOKEN_URL = "https://oauth2.googleapis.com/token"
GMAIL_API_BASE = "https://gmail.googleapis.com/gmail/v1/users/me"
GMAIL_SCOPES = (
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.readonly",
)


def build_oauth_consent_url(
    *,
    client_id: str,
    redirect_uri: str,
    state: str,
    scopes: tuple[str, ...] = GMAIL_SCOPES,
) -> str:
    """Build Google OAuth 2.0 authorization URL with offline refresh token request."""
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(scopes),
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return f"{GOOGLE_OAUTH_AUTH_URL}?{urlencode(params)}"


def _encode_raw_message(
    *,
    sender_email: str,
    to: str,
    subject: str,
    body: str,
    in_reply_to: str | None = None,
) -> str:
    msg = EmailMessage()
    if sender_email:
        msg["From"] = sender_email
    msg["To"] = to
    msg["Subject"] = subject or "Quick note"
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = in_reply_to
    msg.set_content(body)
    return base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii").rstrip("=")


def _extract_gmail_body(payload: dict[str, Any]) -> str:
    body_data = (payload.get("body") or {}).get("data")
    if body_data:
        padded = body_data + "=" * (-len(body_data) % 4)
        return base64.urlsafe_b64decode(padded).decode("utf-8", errors="replace").strip()
    for part in payload.get("parts") or []:
        if part.get("mimeType") == "text/plain":
            nested = _extract_gmail_body(part)
            if nested:
                return nested
    for part in payload.get("parts") or []:
        nested = _extract_gmail_body(part)
        if nested:
            return nested
    return ""


def _header_map(headers: list[dict[str, Any]]) -> dict[str, str]:
    out: dict[str, str] = {}
    for item in headers:
        name = str(item.get("name") or "").lower()
        if name:
            out[name] = str(item.get("value") or "")
    return out


class GmailOAuthClient:
    """Optional Gmail API OAuth 2.0 client built on httpx."""

    channel_name = "gmail"

    def __init__(
        self,
        *,
        client_id: str = "",
        client_secret: str = "",
        redirect_uri: str = "",
        access_token: str = "",
        refresh_token: str = "",
        sender_email: str = "",
        timeout: float = 20.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.client_id = client_id.strip()
        self.client_secret = client_secret.strip()
        self.redirect_uri = redirect_uri.strip()
        self.access_token = access_token.strip()
        self.refresh_token = refresh_token.strip()
        self.sender_email = sender_email.strip()
        self.timeout = timeout
        self._transport = transport

    @property
    def is_configured(self) -> bool:
        return bool(self.access_token or (self.client_id and self.client_secret and self.refresh_token))

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=self.timeout, transport=self._transport)

    async def exchange_code(self, code: str) -> dict[str, Any]:
        """Exchange authorization code for access + refresh tokens."""
        async with self._client() as client:
            resp = await client.post(
                GOOGLE_OAUTH_TOKEN_URL,
                data={
                    "code": code,
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "redirect_uri": self.redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            resp.raise_for_status()
            data = resp.json()
            self.access_token = str(data.get("access_token") or "")
            if data.get("refresh_token"):
                self.refresh_token = str(data["refresh_token"])
            return data

    async def refresh_access_token(self) -> dict[str, Any]:
        """Refresh the Gmail API access token using the stored refresh token."""
        if not (self.client_id and self.client_secret and self.refresh_token):
            raise RuntimeError("Missing Gmail OAuth refresh credentials.")
        async with self._client() as client:
            resp = await client.post(
                GOOGLE_OAUTH_TOKEN_URL,
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "refresh_token": self.refresh_token,
                    "grant_type": "refresh_token",
                },
            )
            resp.raise_for_status()
            data = resp.json()
            self.access_token = str(data.get("access_token") or "")
            return data

    async def _ensure_access_token(self) -> str:
        if self.access_token:
            return self.access_token
        if self.refresh_token and self.client_id and self.client_secret:
            await self.refresh_access_token()
            return self.access_token
        return ""

    async def send(self, message: OutboundMessage) -> SendResult:
        token = await self._ensure_access_token()
        if not token:
            return SendResult(
                ok=False,
                channel=self.channel_name,
                status="failed",
                error="Gmail OAuth access/refresh token is not configured.",
            )
        if not message.to or "@" not in message.to:
            return SendResult(
                ok=False,
                channel=self.channel_name,
                status="failed",
                error="Valid recipient email address is required.",
            )

        raw = _encode_raw_message(
            sender_email=self.sender_email,
            to=message.to,
            subject=message.subject or "Quick note",
            body=message.body,
            in_reply_to=message.in_reply_to,
        )
        if message.dry_run:
            return SendResult(
                ok=True,
                channel=self.channel_name,
                status="draft",
                metadata={"dry_run": True, "transport": "gmail_oauth"},
            )

        payload: dict[str, Any] = {"raw": raw}
        if message.thread_id:
            payload["threadId"] = message.thread_id

        try:
            async with self._client() as client:
                resp = await client.post(
                    f"{GMAIL_API_BASE}/messages/send",
                    headers={"Authorization": f"Bearer {token}"},
                    json=payload,
                )
                if resp.status_code == 401 and self.refresh_token:
                    await self.refresh_access_token()
                    resp = await client.post(
                        f"{GMAIL_API_BASE}/messages/send",
                        headers={"Authorization": f"Bearer {self.access_token}"},
                        json=payload,
                    )
                resp.raise_for_status()
                data = resp.json()
            return SendResult(
                ok=True,
                channel=self.channel_name,
                status="sent",
                external_message_id=data.get("id"),
                thread_id=data.get("threadId"),
                metadata={"transport": "gmail_oauth", "to": message.to},
            )
        except Exception as exc:
            return SendResult(
                ok=False,
                channel=self.channel_name,
                status="failed",
                error=f"Gmail OAuth send failed: {exc}",
            )

    async def poll_replies(self, *, max_results: int = 20, query: str = "in:inbox") -> list[InboundMessage]:
        token = await self._ensure_access_token()
        if not token:
            return []
        inbound: list[InboundMessage] = []
        async with self._client() as client:
            list_resp = await client.get(
                f"{GMAIL_API_BASE}/messages",
                headers={"Authorization": f"Bearer {token}"},
                params={"maxResults": max_results, "q": query},
            )
            if list_resp.status_code == 401 and self.refresh_token:
                await self.refresh_access_token()
                list_resp = await client.get(
                    f"{GMAIL_API_BASE}/messages",
                    headers={"Authorization": f"Bearer {self.access_token}"},
                    params={"maxResults": max_results, "q": query},
                )
            list_resp.raise_for_status()
            refs = list_resp.json().get("messages") or []
            for ref in refs:
                msg_id = ref.get("id")
                if not msg_id:
                    continue
                detail_resp = await client.get(
                    f"{GMAIL_API_BASE}/messages/{msg_id}",
                    headers={"Authorization": f"Bearer {self.access_token or token}"},
                    params={"format": "full"},
                )
                if detail_resp.status_code != 200:
                    continue
                detail = detail_resp.json()
                payload = detail.get("payload") or {}
                headers = _header_map(payload.get("headers") or [])
                _, sender_email = parseaddr(headers.get("from", ""))
                sender_email = sender_email.strip().lower()
                if not sender_email or (
                    self.sender_email and sender_email == self.sender_email.lower()
                ):
                    continue
                body = _extract_gmail_body(payload)
                if not body:
                    continue
                refs_raw = headers.get("references", "")
                inbound.append(
                    InboundMessage(
                        channel=self.channel_name,
                        external_message_id=headers.get("message-id") or str(msg_id),
                        sender=sender_email,
                        subject=headers.get("subject") or None,
                        body=body,
                        thread_id=detail.get("threadId") or headers.get("in-reply-to"),
                        in_reply_to=headers.get("in-reply-to") or None,
                        references=[r.strip() for r in refs_raw.split() if r.strip()],
                        received_at=headers.get("date") or None,
                        metadata={"source": "gmail_oauth", "gmail_id": msg_id},
                    )
                )
        return inbound
