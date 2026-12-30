"""Pluggable AI Hub package."""

from app.services.ai_hub.base import (
    AIProvider,
    AIProviderError,
    AIRequest,
    AIResponse,
    AITaskType,
)
from app.services.ai_hub.hub import DEFAULT_FALLBACK_ORDER, PROVIDER_SECRET_KEYS, AIHub
from app.services.ai_hub.manual_handoff import (
    CHATGPT_URL,
    GEMINI_URL,
    build_manual_handoff_prompt,
    parse_manual_handoff_response,
)

__all__ = [
    "AIHub",
    "AIProvider",
    "AIProviderError",
    "AIRequest",
    "AIResponse",
    "AITaskType",
    "CHATGPT_URL",
    "DEFAULT_FALLBACK_ORDER",
    "GEMINI_URL",
    "PROVIDER_SECRET_KEYS",
    "build_manual_handoff_prompt",
    "parse_manual_handoff_response",
]
