"""Communication channel adapters for Zero-Cost AI Executive."""

from app.services.channels.baileys_client import BaileysSidecarClient
from app.services.channels.base import (
    ChannelAdapter,
    InboundMessage,
    OutboundMessage,
    SendResult,
)
from app.services.channels.gmail_oauth import GmailOAuthClient
from app.services.channels.gmail_smtp_imap import GmailSmtpImapAdapter
from app.services.channels.social_dm import SocialDMAdapter, build_dm_draft
from app.services.channels.stubs import (
    PSTN_VOICE_DEFERRED_NOTE,
    AndroidSmsStubAdapter,
    TelegramStubAdapter,
)
from app.services.channels.whatsapp_click import WhatsAppClickAdapter, build_wame_url

__all__ = [
    "AndroidSmsStubAdapter",
    "BaileysSidecarClient",
    "ChannelAdapter",
    "GmailOAuthClient",
    "GmailSmtpImapAdapter",
    "InboundMessage",
    "OutboundMessage",
    "PSTN_VOICE_DEFERRED_NOTE",
    "SendResult",
    "SocialDMAdapter",
    "TelegramStubAdapter",
    "WhatsAppClickAdapter",
    "build_dm_draft",
    "build_wame_url",
]
