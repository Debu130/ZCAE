"""Gmail SMTP sender (STARTTLS/SSL) and IMAP reply poller using App Password."""

from __future__ import annotations

import asyncio
import email
import imaplib
import smtplib
import ssl
from email.header import decode_header
from email.message import EmailMessage
from email.utils import make_msgid, parseaddr
from typing import Any

from app.services.channels.base import InboundMessage, OutboundMessage, SendResult

DEFAULT_SMTP_HOST = "smtp.gmail.com"
DEFAULT_SMTP_PORT = 587
DEFAULT_IMAP_HOST = "imap.gmail.com"
DEFAULT_IMAP_PORT = 993


def _decode_mime_header(raw: str | None) -> str:
    if not raw:
        return ""
    parts: list[str] = []
    for chunk, charset in decode_header(raw):
        if isinstance(chunk, bytes):
            parts.append(chunk.decode(charset or "utf-8", errors="replace"))
        else:
            parts.append(str(chunk))
    return "".join(parts).strip()


def _extract_text_body(msg: email.message.Message) -> str:
    if msg.is_multipart():
        plain_parts: list[str] = []
        for part in msg.walk():
            content_type = part.get_content_type()
            disposition = str(part.get("Content-Disposition") or "").lower()
            if "attachment" in disposition:
                continue
            if content_type == "text/plain":
                payload = part.get_payload(decode=True)
                if payload is not None:
                    charset = part.get_content_charset() or "utf-8"
                    plain_parts.append(payload.decode(charset, errors="replace"))
        if plain_parts:
            return "\n".join(plain_parts).strip()
    payload = msg.get_payload(decode=True)
    if payload is not None:
        charset = msg.get_content_charset() or "utf-8"
        return payload.decode(charset, errors="replace").strip()
    return str(msg.get_payload() or "").strip()


class GmailSmtpImapAdapter:
    """App Password Gmail adapter for SMTP sending and IMAP reply polling."""

    channel_name = "gmail"

    def __init__(
        self,
        *,
        email_address: str,
        app_password: str,
        sender_name: str = "AI Executive",
        smtp_host: str = DEFAULT_SMTP_HOST,
        smtp_port: int = DEFAULT_SMTP_PORT,
        imap_host: str = DEFAULT_IMAP_HOST,
        imap_port: int = DEFAULT_IMAP_PORT,
        timeout: float = 20.0,
    ) -> None:
        self.email_address = email_address.strip()
        self.app_password = app_password
        self.sender_name = sender_name.strip() or "AI Executive"
        self.smtp_host = smtp_host
        self.smtp_port = smtp_port
        self.imap_host = imap_host
        self.imap_port = imap_port
        self.timeout = timeout

    @property
    def is_configured(self) -> bool:
        return bool(self.email_address and self.app_password)

    def _build_email_message(self, message: OutboundMessage) -> tuple[EmailMessage, str]:
        msg = EmailMessage()
        msg_id = make_msgid(domain=self.email_address.split("@")[-1] or "localhost")
        msg["Message-ID"] = msg_id
        msg["From"] = f"{self.sender_name} <{self.email_address}>"
        msg["To"] = message.to
        msg["Subject"] = message.subject or "Quick note"
        if message.in_reply_to:
            msg["In-Reply-To"] = message.in_reply_to
            msg["References"] = message.in_reply_to
        msg.set_content(message.body)
        return msg, msg_id

    def _send_sync(self, message: OutboundMessage) -> SendResult:
        if not self.is_configured:
            return SendResult(
                ok=False,
                channel=self.channel_name,
                status="failed",
                error="Gmail SMTP credentials (gmail_address and gmail_app_password) are not configured.",
            )
        if not message.to or "@" not in message.to:
            return SendResult(
                ok=False,
                channel=self.channel_name,
                status="failed",
                error="Valid recipient email address is required.",
            )

        mime_msg, msg_id = self._build_email_message(message)
        if message.dry_run:
            return SendResult(
                ok=True,
                channel=self.channel_name,
                status="draft",
                external_message_id=msg_id,
                thread_id=message.thread_id or message.in_reply_to or msg_id,
                metadata={"dry_run": True, "to": message.to},
            )

        context = ssl.create_default_context()
        try:
            if self.smtp_port == 465:
                with smtplib.SMTP_SSL(
                    self.smtp_host,
                    self.smtp_port,
                    timeout=self.timeout,
                    context=context,
                ) as smtp:
                    smtp.login(self.email_address, self.app_password)
                    smtp.send_message(mime_msg)
            else:
                with smtplib.SMTP(
                    self.smtp_host,
                    self.smtp_port,
                    timeout=self.timeout,
                ) as smtp:
                    smtp.ehlo()
                    smtp.starttls(context=context)
                    smtp.ehlo()
                    smtp.login(self.email_address, self.app_password)
                    smtp.send_message(mime_msg)
            return SendResult(
                ok=True,
                channel=self.channel_name,
                status="sent",
                external_message_id=msg_id,
                thread_id=message.thread_id or message.in_reply_to or msg_id,
                metadata={"transport": "smtp", "to": message.to},
            )
        except Exception as exc:
            return SendResult(
                ok=False,
                channel=self.channel_name,
                status="failed",
                error=f"SMTP send failed: {exc}",
            )

    async def send(self, message: OutboundMessage) -> SendResult:
        return await asyncio.to_thread(self._send_sync, message)

    def _test_connection_sync(self) -> dict[str, Any]:
        if not self.is_configured:
            return {
                "ok": False,
                "smtp_ok": False,
                "imap_ok": False,
                "error": "Gmail address or App Password is not configured.",
            }
        smtp_ok = False
        imap_ok = False
        errors: list[str] = []
        context = ssl.create_default_context()
        try:
            if self.smtp_port == 465:
                with smtplib.SMTP_SSL(
                    self.smtp_host, self.smtp_port, timeout=self.timeout, context=context
                ) as smtp:
                    smtp.login(self.email_address, self.app_password)
                    smtp.noop()
            else:
                with smtplib.SMTP(
                    self.smtp_host, self.smtp_port, timeout=self.timeout
                ) as smtp:
                    smtp.ehlo()
                    smtp.starttls(context=context)
                    smtp.ehlo()
                    smtp.login(self.email_address, self.app_password)
                    smtp.noop()
            smtp_ok = True
        except Exception as exc:
            errors.append(f"SMTP error: {exc}")

        try:
            with imaplib.IMAP4_SSL(
                self.imap_host, self.imap_port, ssl_context=context
            ) as imap:
                imap.login(self.email_address, self.app_password)
                imap.select("INBOX", readonly=True)
                imap_ok = True
        except Exception as exc:
            errors.append(f"IMAP error: {exc}")

        return {
            "ok": smtp_ok and imap_ok,
            "smtp_ok": smtp_ok,
            "imap_ok": imap_ok,
            "error": "; ".join(errors) if errors else None,
        }

    async def test_connection(self) -> dict[str, Any]:
        return await asyncio.to_thread(self._test_connection_sync)

    def _poll_replies_sync(
        self,
        *,
        limit: int = 25,
        unseen_only: bool = True,
    ) -> list[InboundMessage]:
        if not self.is_configured:
            return []
        messages: list[InboundMessage] = []
        context = ssl.create_default_context()
        criterion = "UNSEEN" if unseen_only else "ALL"

        with imaplib.IMAP4_SSL(
            self.imap_host, self.imap_port, ssl_context=context
        ) as imap:
            imap.login(self.email_address, self.app_password)
            imap.select("INBOX", readonly=True)
            status, data = imap.search(None, criterion)
            if status != "OK" or not data or not data[0]:
                return []
            ids = data[0].split()[-limit:]
            for raw_id in reversed(ids):
                fetch_status, msg_data = imap.fetch(raw_id, "(RFC822)")
                if fetch_status != "OK" or not msg_data:
                    continue
                raw_bytes = None
                for part in msg_data:
                    if isinstance(part, tuple) and len(part) >= 2:
                        raw_bytes = part[1]
                        break
                if not raw_bytes:
                    continue
                parsed = email.message_from_bytes(raw_bytes)
                msg_id = (parsed.get("Message-ID") or "").strip()
                if not msg_id:
                    msg_id = f"imap-{raw_id.decode('ascii', errors='ignore')}"
                _, sender_email = parseaddr(parsed.get("From") or "")
                sender_email = sender_email.strip().lower()
                if not sender_email or sender_email == self.email_address.lower():
                    continue
                in_reply_to = (parsed.get("In-Reply-To") or "").strip() or None
                refs_raw = (parsed.get("References") or "").strip()
                references = [r.strip() for r in refs_raw.split() if r.strip()]
                subject = _decode_mime_header(parsed.get("Subject"))
                body = _extract_text_body(parsed)
                if not body:
                    continue
                messages.append(
                    InboundMessage(
                        channel=self.channel_name,
                        external_message_id=msg_id,
                        sender=sender_email,
                        subject=subject or None,
                        body=body,
                        thread_id=in_reply_to or (references[0] if references else msg_id),
                        in_reply_to=in_reply_to,
                        references=references,
                        received_at=parsed.get("Date"),
                        metadata={"source": "imap"},
                    )
                )
        return messages

    async def poll_replies(
        self,
        *,
        limit: int = 25,
        unseen_only: bool = True,
    ) -> list[InboundMessage]:
        return await asyncio.to_thread(
            self._poll_replies_sync,
            limit=limit,
            unseen_only=unseen_only,
        )
