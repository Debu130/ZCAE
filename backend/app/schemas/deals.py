"""Deal pipeline DTO schemas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

DealStage = Literal[
    "draft",
    "outreach",
    "replied",
    "negotiating",
    "meeting_booked",
    "proposal_sent",
    "closed_won",
    "closed_lost",
    "opted_out",
]


class DealUpdateRequest(BaseModel):
    service_id: str | None = None
    strategy_tag: str | None = Field(default=None, max_length=120)
    strategy_summary: str | None = Field(default=None, max_length=4000)
    pain_points: list[str] | None = None
    pitch_angle: str | None = Field(default=None, max_length=2000)
    stage: DealStage | None = None
    currency: Literal["INR", "USD"] | None = None
    quoted_price: float | None = Field(default=None, ge=0)
    discount_pct: float | None = Field(default=None, ge=0, le=100)
    deal_value: float | None = Field(default=None, ge=0)
    booking_url_sent: bool | None = None
    next_followup_at: str | None = None
    followup_count: int | None = Field(default=None, ge=0)
    max_followups: int | None = Field(default=None, ge=0, le=20)


class DealResponse(BaseModel):
    id: str
    lead_id: str
    service_id: str | None = None
    strategy_tag: str | None = None
    strategy_summary: str | None = None
    pain_points: list[str]
    pitch_angle: str | None = None
    stage: DealStage
    currency: Literal["INR", "USD"]
    quoted_price: float | None = None
    discount_pct: float | None = None
    deal_value: float | None = None
    booking_url_sent: bool
    next_followup_at: str | None = None
    followup_count: int
    max_followups: int
    created_at: str
    updated_at: str


class DealDetailResponse(DealResponse):
    lead: dict[str, Any] | None = None
    messages: list[dict[str, Any]] = Field(default_factory=list)


class DealListResponse(BaseModel):
    items: list[DealResponse]
    total: int
    limit: int
    offset: int
