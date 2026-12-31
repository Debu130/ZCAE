"""DTO schemas for in-app AI conversations and streaming/non-streaming chat."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ConversationCreateRequest(BaseModel):
    title: str | None = Field(default="New chat", max_length=160)
    provider: str | None = Field(default=None, max_length=64)
    model: str | None = Field(default=None, max_length=128)
    system_prompt: str | None = Field(default=None, max_length=4000)


class ChatMessageResponse(BaseModel):
    id: str
    conversation_id: str
    user_id: str
    role: str
    content: str
    provider: str | None = None
    model: str | None = None
    status: str
    error_message: str | None = None
    latency_ms: int | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class ConversationResponse(BaseModel):
    id: str
    user_id: str
    title: str
    provider: str | None = None
    model: str | None = None
    system_prompt: str | None = None
    created_at: str
    updated_at: str


class ConversationDetailResponse(ConversationResponse):
    messages: list[ChatMessageResponse] = Field(default_factory=list)


class ConversationListResponse(BaseModel):
    items: list[ConversationResponse]
    total: int


class ChatSendRequest(BaseModel):
    conversation_id: str | None = None
    provider: str | None = Field(default=None, max_length=64)
    model: str | None = Field(default=None, max_length=128)
    message: str = Field(min_length=1, max_length=32000)
    system_prompt: str | None = Field(default=None, max_length=4000)
    retry_message_id: str | None = None


class ChatSendResponse(BaseModel):
    conversation: ConversationResponse
    user_message: ChatMessageResponse
    assistant_message: ChatMessageResponse
    provider: str
    model: str
    latency_ms: int = 0
