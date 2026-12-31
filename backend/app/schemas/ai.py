"""AI Hub & manual handoff DTO schemas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

AIProviderName = Literal[
    "chatgpt_oauth",
    "ollama",
    "gemini",
    "groq",
    "openrouter",
    "custom_openai",
    "manual_handoff",
]


class AIProviderStatus(BaseModel):
    name: AIProviderName
    display_name: str = ""
    enabled: bool
    configured: bool
    model: str
    base_url: str | None = None
    has_api_key: bool = False
    api_key_hint: str = ""
    cooldown_until: str | None = None
    last_error: str | None = None
    # Live OAuth / capability / eligibility metadata (populated for chatgpt_oauth and catalog UI)
    connection_state: str | None = None
    requires_api_key: bool = True
    requires_approval: bool = False
    approval_url: str | None = None
    eligibility_note: str | None = None
    has_plan_usage_scope: bool | None = None
    plan_type: str | None = None
    account_email: str | None = None
    capabilities: list[str] = Field(default_factory=list)


class AIProvidersResponse(BaseModel):
    fallback_order: list[str]
    preferred_provider: str | None = None
    providers: list[AIProviderStatus]


class AIProvidersUpdateRequest(BaseModel):
    fallback_order: list[str] | None = None
    preferred_provider: str | None = None
    ollama_base_url: str | None = None
    ollama_model: str | None = None
    gemini_model: str | None = None
    groq_model: str | None = None
    openrouter_model: str | None = None
    custom_openai_base_url: str | None = None
    custom_openai_model: str | None = None
    api_keys: dict[str, str | None] = Field(default_factory=dict)


class AIProviderTestResponse(BaseModel):
    provider: str
    ok: bool
    latency_ms: int = 0
    model: str = ""
    message: str = ""


class ManualHandoffBuildRequest(BaseModel):
    lead_id: str
    service_id: str | None = None
    task_type: Literal["strategy", "reply", "initial_outreach"] = "strategy"
    inbound_message: str | None = None
    channel: str = "gmail"


class ManualHandoffBuildResponse(BaseModel):
    prompt: str
    chatgpt_url: str
    gemini_url: str
    lead_id: str
    task_type: str


class ManualHandoffImportRequest(BaseModel):
    lead_id: str
    deal_id: str | None = None
    service_id: str | None = None
    channel: str = "gmail"
    raw_response: str = Field(min_length=1)
    subject: str | None = None
    proposed_price: float | None = Field(default=None, ge=0)


class AIRunResponse(BaseModel):
    id: str
    provider: str
    model: str
    task_type: str
    lead_id: str | None = None
    status: str
    latency_ms: int
    prompt_tokens_est: int
    completion_tokens_est: int
    error_message: str | None = None
    created_at: str


class AIRunListResponse(BaseModel):
    items: list[AIRunResponse]
    metadata: dict[str, Any] = Field(default_factory=dict)
