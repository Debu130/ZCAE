"""Honest Phase-2 channel stubs and explicit PSTN voice deferral note."""

from __future__ import annotations

from app.services.channels.base import OutboundMessage, SendResult

PSTN_VOICE_DEFERRED_NOTE = (
    "Automated PSTN AI voice calling is deferred from v1 because carrier/telephony fees "
    "prevent reliable zero-cost calling."
)


class TelegramStubAdapter:
    """Phase-2 stub for outbound Telegram Bot lead outreach."""

    channel_name = "telegram_stub"

    async def send(self, message: OutboundMessage) -> SendResult:
        return SendResult(
            ok=False,
            channel=self.channel_name,
            status="stub",
            error=(
                "Telegram bot outreach is a Phase-2 stub in v1. "
                "Telegram is currently active for internal owner alerts only."
            ),
            metadata={"phase": "phase_2_stub", "target": message.to},
        )


class AndroidSmsStubAdapter:
    """Phase-2 stub for Android SMS gateway integration."""

    channel_name = "sms_stub"

    async def send(self, message: OutboundMessage) -> SendResult:
        return SendResult(
            ok=False,
            channel=self.channel_name,
            status="stub",
            error=(
                "Android SMS gateway outreach is a Phase-2 stub in v1. "
                "Use Gmail or wa.me click-to-chat drafts for zero-cost outreach today."
            ),
            metadata={"phase": "phase_2_stub", "target": message.to},
        )
