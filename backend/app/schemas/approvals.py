"""Human-in-the-loop Approval Queue DTO schemas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

ApprovalActionType = Literal[
    "initial_outreach",
    "pricing",
    "discount",
    "contract",
    "escalation",
    "guardrail_violation",
    "manual_handoff",
]
ApprovalStatus = Literal["pending", "approved", "edited_approved", "rejected", "expired"]


class ApprovalDecisionRequest(BaseModel):
    note: str | None = Field(default=None, max_length=1000)


class ApprovalEditApproveRequest(BaseModel):
    subject: str | None = Field(default=None, max_length=500)
    body: str = Field(min_length=1, max_length=10000)
    quoted_price: float | None = Field(default=None, ge=0)
    discount_pct: float | None = Field(default=None, ge=0, le=100)
    note: str | None = Field(default=None, max_length=1000)


class ApprovalResponse(BaseModel):
    id: str
    lead_id: str
    deal_id: str | None = None
    message_id: str | None = None
    action_type: ApprovalActionType
    reason: str
    risk_flags: list[str]
    proposed_payload: dict[str, Any]
    status: ApprovalStatus
    decision_note: str | None = None
    decided_at: str | None = None
    created_at: str


class ApprovalListResponse(BaseModel):
    items: list[ApprovalResponse]
    total: int
    limit: int
    offset: int
