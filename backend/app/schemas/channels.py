"""Communication channels DTO schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ChannelInfo(BaseModel):
    name: str
    enabled: bool
    configured: bool
    status: str
    mode: str
    note: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class ChannelsStatusResponse(BaseModel):
    channels: list[ChannelInfo]
    gmail_sends_today: int = 0
    gmail_daily_warn_threshold: int = 40
    rate_warning: str | None = None
    pstn_voice_note: str = (
        "Automated PSTN AI voice calling is deferred from v1 due to carrier/telephony costs."
    )


class BaileysSendTestRequest(BaseModel):
    to: str = Field(min_length=5, max_length=32)
    text: str = Field(default="Test message from Zero-Cost AI Executive", max_length=2000)
    dry_run: bool = True
