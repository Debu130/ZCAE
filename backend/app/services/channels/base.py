"""Base protocol and DTOs for communication channel adapters."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(slots=True)
class OutboundMessage:
    """Normalized outbound message passed to any ChannelAdapter."""

    to: str
    body: str
    subject: str | None = None
    lead_id: str | None = None
    message_id: str | None = None
    thread_id: str | None = None
    in_reply_to: str | None = None
    profile_url: str | None = None
    dry_run: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class InboundMessage:
    """Normalized inbound reply retrieved from a channel poller."""

    channel: str
    external_message_id: str
    sender: str
    body: str
    subject: str | None = None
    thread_id: str | None = None
    in_reply_to: str | None = None
    references: list[str] = field(default_factory=list)
    received_at: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class SendResult:
    """Result returned by ChannelAdapter.send()."""

    ok: bool
    channel: str
    status: str  # "sent" | "draft" | "failed" | "stub"
    external_message_id: str | None = None
    thread_id: str | None = None
    action_url: str | None = None
    error: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


class ChannelAdapter(Protocol):
    """Protocol implemented by all communication channel adapters."""

    channel_name: str

    async def send(self, message: OutboundMessage) -> SendResult: ...
