"""Service Catalog & Negotiation Playbook DTO schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Currency = Literal["INR", "USD"]


class FAQItem(BaseModel):
    q: str = Field(min_length=1, max_length=500)
    a: str = Field(min_length=1, max_length=2000)


class ObjectionScript(BaseModel):
    objection: str = Field(min_length=1, max_length=500)
    response: str = Field(min_length=1, max_length=2000)


class ServiceCreateRequest(BaseModel):
    slug: str | None = Field(default=None, max_length=120)
    name: str = Field(min_length=1, max_length=160)
    category: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)
    currency: Currency = "INR"
    target_price: float = Field(ge=0)
    floor_price: float = Field(ge=0)
    max_discount_pct: float = Field(default=15.0, ge=0, le=100)
    delivery_time_days: int = Field(default=14, ge=1, le=365)
    value_props: list[str] = Field(default_factory=list)
    faq: list[FAQItem] = Field(default_factory=list)
    objection_scripts: list[ObjectionScript] = Field(default_factory=list)
    is_active: bool = True


class ServiceUpdateRequest(BaseModel):
    slug: str | None = Field(default=None, max_length=120)
    name: str | None = Field(default=None, min_length=1, max_length=160)
    category: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    currency: Currency | None = None
    target_price: float | None = Field(default=None, ge=0)
    floor_price: float | None = Field(default=None, ge=0)
    max_discount_pct: float | None = Field(default=None, ge=0, le=100)
    delivery_time_days: int | None = Field(default=None, ge=1, le=365)
    value_props: list[str] | None = None
    faq: list[FAQItem] | None = None
    objection_scripts: list[ObjectionScript] | None = None
    is_active: bool | None = None


class ServiceResponse(BaseModel):
    id: str
    slug: str
    name: str
    category: str
    description: str
    currency: Currency
    target_price: float
    floor_price: float
    max_discount_pct: float
    delivery_time_days: int
    value_props: list[str]
    faq: list[FAQItem]
    objection_scripts: list[ObjectionScript]
    is_active: bool
    is_custom: bool
    created_at: str
    updated_at: str


class ServiceDeleteResponse(BaseModel):
    id: str
    action: Literal["deleted", "deactivated"]
