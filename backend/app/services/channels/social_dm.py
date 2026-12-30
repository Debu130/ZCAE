"""LinkedIn and Instagram copy-ready DM draft builder."""

from __future__ import annotations

from app.services.channels.base import OutboundMessage, SendResult

_DEFAULT_PROFILE_URLS = {
    "linkedin_dm": "https://www.linkedin.com/messaging/",
    "instagram_dm": "https://www.instagram.com/direct/inbox/",
}


def build_dm_draft(
    channel: str,
    body: str,
    *,
    profile_url: str | None = None,
    handle: str | None = None,
) -> dict[str, str]:
    """Build a copy-ready social DM payload with safe target URL."""
    target_url = (profile_url or "").strip()
    if not target_url and channel == "instagram_dm" and handle:
        cleaned = handle.strip().lstrip("@")
        target_url = f"https://www.instagram.com/{cleaned}/" if cleaned else ""
    if not target_url:
        target_url = _DEFAULT_PROFILE_URLS.get(channel, "")

    return {
        "channel": channel,
        "copy_text": (body or "").strip(),
        "target_url": target_url,
        "delivery_mode": "copy_ready_manual_dm",
    }


class SocialDMAdapter:
    """Produces copy-ready LinkedIn/Instagram DM drafts without ToS-violating scraping."""

    def __init__(self, channel_name: str = "linkedin_dm") -> None:
        if channel_name not in ("linkedin_dm", "instagram_dm"):
            raise ValueError(f"Unsupported social DM channel: {channel_name}")
        self.channel_name = channel_name

    async def send(self, message: OutboundMessage) -> SendResult:
        draft = build_dm_draft(
            self.channel_name,
            message.body,
            profile_url=message.profile_url,
            handle=message.to,
        )
        return SendResult(
            ok=True,
            channel=self.channel_name,
            status="draft",
            action_url=draft["target_url"] or None,
            metadata=draft,
        )
