"""Omnichannel message DTO schemas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

MessageChannel = Literal[
    "gmail",
    "whatsapp_click",
    "whatsapp_baileys",
    "linkedin_dm",
    "instagram_dm",
    "telegram_stub",
    "sms_stub",
]


class MessageDraftRequest(BaseModel):
    lead_id: str
    deal_id: str | None = None
    service_id: str | None = None
    channel: MessageChannel = "gmail"
    instructions: str | None = None
    subject: str | None = None
    body: str | None = None
    proposed_price: float | None = Field(default=None, ge=0)


class InboundSimulateRequest(BaseModel):
    lead_id: str
    deal_id: str | None = None
    channel: MessageChannel = "gmail"
    subject: str | None = None
    body: str = Field(min_length=1)
    external_message_id: str | None = None


class MessageResponse(BaseModel):
    id: str
    lead_id: str
    deal_id: str | None = None
    channel: MessageChannel
    direction: Literal["outbound", "inbound"]
    status: Literal[
        "draft",
        "pending_approval",
        "approved",
        "sent",
        "delivered",
        "failed",
        "received",
        "rejected",
    ]
    subject: str | None = None
    body: str
    language: str
    external_message_id: str | None = None
    thread_id: str | None = None
    in_reply_to: str | None = None
    intent: str | None = None
    is_autonomous: bool
    metadata: dict[str, Any]
    error_message: str | None = None
    sent_at: str | None = None
    created_at: str


class MessageListResponse(BaseModel):
    items: list[MessageResponse]
    total: int
    limit: int
    offset: int
