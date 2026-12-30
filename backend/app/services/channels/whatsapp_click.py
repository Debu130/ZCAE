"""Zero-risk WhatsApp click-to-chat (wa.me) draft builder."""

from __future__ import annotations

import re
from urllib.parse import quote

from app.services.channels.base import OutboundMessage, SendResult

_NON_DIGIT_RE = re.compile(r"\D+")


def digits_only_phone(phone: str) -> str:
    """Strip everything except digits from a phone number for wa.me URLs."""
    return _NON_DIGIT_RE.sub("", phone or "")


def build_wame_url(phone: str, text: str) -> str:
    """Build a standard https://wa.me/<digitsOnly>?text=<urlencoded> link."""
    digits = digits_only_phone(phone)
    encoded_text = quote(text or "", safe="")
    if not digits:
        return f"https://wa.me/?text={encoded_text}"
    return f"https://wa.me/{digits}?text={encoded_text}"


class WhatsAppClickAdapter:
    """Builds zero-ban-risk wa.me click-to-chat drafts (no automated sending)."""

    channel_name = "whatsapp_click"

    async def send(self, message: OutboundMessage) -> SendResult:
        digits = digits_only_phone(message.to)
        if not digits:
            return SendResult(
                ok=False,
                channel=self.channel_name,
                status="failed",
                error="A valid phone number is required to build a wa.me link.",
            )
        wame_url = build_wame_url(digits, message.body)
        return SendResult(
            ok=True,
            channel=self.channel_name,
            status="draft",
            action_url=wame_url,
            metadata={
                "wame_url": wame_url,
                "phone_digits": digits,
                "delivery_mode": "manual_click_to_chat",
                "ban_risk": "none",
            },
        )
