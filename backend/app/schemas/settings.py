"""Settings, secrets metadata, and outreach control DTO schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

ALLOWED_SECRET_KEYS: tuple[str, ...] = (
    "gemini_api_key",
    "groq_api_key",
    "openrouter_api_key",
    "custom_openai_api_key",
    "gmail_address",
    "gmail_app_password",
    "gmail_oauth_client_id",
    "gmail_oauth_client_secret",
    "gmail_oauth_refresh_token",
    "gmail_oauth_access_token",
    "telegram_bot_token",
    "telegram_chat_id",
    "wa_sidecar_token",
)

DEFAULT_SETTINGS: dict[str, Any] = {
    "outreach_paused": False,
    "daily_send_limit": 100,
    "gmail_daily_warn_threshold": 40,
    "gmail_account_type": "personal",
    "dedup_enabled": True,
    "enrichment_enabled": False,
    "auto_reply_standard": True,
    "auto_followup_enabled": True,
    "require_approval_initial_outreach": True,
    "require_approval_pricing": True,
    "booking_url": "",
    "sender_name": "AI Executive",
    "business_name": "",
    "default_currency": "INR",
    "alerts_email_enabled": False,
    "alerts_email_to": "",
    "alerts_telegram_enabled": False,
    "baileys_enabled": False,
    "baileys_hourly_limit": 15,
    "baileys_daily_limit": 60,
    "ai_fallback_order": ["ollama", "gemini", "groq", "openrouter", "custom_openai"],
    "ollama_base_url": "http://127.0.0.1:11434",
    "ollama_model": "llama3.2",
    "gemini_model": "gemini-2.0-flash",
    "groq_model": "llama-3.3-70b-versatile",
    "openrouter_model": "meta-llama/llama-3.3-70b-instruct:free",
    "custom_openai_base_url": "",
    "custom_openai_model": "",
}


class SecretMeta(BaseModel):
    is_set: bool
    hint: str = ""
    updated_at: str | None = None


class SettingsResponse(BaseModel):
    settings: dict[str, Any]
    secrets: dict[str, SecretMeta]
    has_api_key: bool = False
    has_app_password: bool = False
    has_bot_token: bool = False
    has_sidecar_token: bool = False


class SettingsUpdateRequest(BaseModel):
    settings: dict[str, Any] = Field(default_factory=dict)


class SecretsUpdateRequest(BaseModel):
    secrets: dict[str, str | None] = Field(default_factory=dict)


class SecretsUpdateResponse(BaseModel):
    updated_keys: list[str]
    deleted_keys: list[str]
    secrets: dict[str, SecretMeta]
    has_api_key: bool = False
    has_app_password: bool = False
    has_bot_token: bool = False
    has_sidecar_token: bool = False


class PauseRequest(BaseModel):
    paused: bool
    reason: str | None = None


class PauseResponse(BaseModel):
    outreach_paused: bool
    reason: str | None = None
