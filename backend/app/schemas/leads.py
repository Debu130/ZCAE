"""Lead CRM and Job Queue DTO schemas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

LeadStatus = Literal[
    "new",
    "enriched",
    "strategized",
    "contacted",
    "replied",
    "meeting_booked",
    "won",
    "lost",
    "opted_out",
]


class LeadCreateRequest(BaseModel):
    business_name: str = Field(min_length=1, max_length=255)
    contact_name: str | None = Field(default=None, max_length=255)
    email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=64)
    website: str | None = Field(default=None, max_length=512)
    socials: dict[str, Any] = Field(default_factory=dict)
    city: str | None = Field(default=None, max_length=128)
    category: str | None = Field(default=None, max_length=128)
    language: str = Field(default="en", max_length=32)
    language_override: bool = False
    raw_text: str | None = None
    skip_dedup: bool = False


class LeadUpdateRequest(BaseModel):
    business_name: str | None = Field(default=None, min_length=1, max_length=255)
    contact_name: str | None = Field(default=None, max_length=255)
    email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=64)
    website: str | None = Field(default=None, max_length=512)
    socials: dict[str, Any] | None = None
    city: str | None = Field(default=None, max_length=128)
    category: str | None = Field(default=None, max_length=128)
    language: str | None = Field(default=None, max_length=32)
    language_override: bool | None = None
    status: LeadStatus | None = None
    do_not_contact: bool | None = None
    dnc_reason: str | None = Field(default=None, max_length=500)


class LeadResponse(BaseModel):
    id: str
    business_name: str
    contact_name: str | None = None
    email: str | None = None
    email_normalized: str | None = None
    phone: str | None = None
    phone_normalized: str | None = None
    website: str | None = None
    socials: dict[str, Any]
    city: str | None = None
    category: str | None = None
    language: str
    language_override: bool
    source_pdf_id: str | None = None
    raw_text: str | None = None
    enrichment: dict[str, Any]
    enrichment_status: str
    dedup_hash: str | None = None
    do_not_contact: bool
    dnc_reason: str | None = None
    dnc_at: str | None = None
    status: LeadStatus
    created_at: str
    updated_at: str


class LeadListResponse(BaseModel):
    items: list[LeadResponse]
    total: int
    limit: int
    offset: int


class LeadDetailResponse(LeadResponse):
    deals: list[dict[str, Any]] = Field(default_factory=list)
    messages: list[dict[str, Any]] = Field(default_factory=list)


class LeadOptOutRequest(BaseModel):
    reason: str = Field(default="Manual opt-out", max_length=500)


class JobResponse(BaseModel):
    id: str
    job_type: Literal["pdf_import", "enrich", "strategize"]
    filename: str | None = None
    file_path: str | None = None
    status: Literal["queued", "running", "completed", "completed_with_warnings", "failed"]
    total_items: int
    processed_items: int
    created_leads: int
    duplicate_leads: int
    warnings: list[str]
    error_message: str | None = None
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None


class JobListResponse(BaseModel):
    items: list[JobResponse]
    total: int
    limit: int
    offset: int
