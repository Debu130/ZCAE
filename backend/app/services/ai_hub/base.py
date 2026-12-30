"""Core protocol and DTOs for the pluggable AI Hub."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol

AITaskType = Literal["extract", "strategy", "reply", "classify", "manual_handoff"]


class AIProviderError(RuntimeError):
    """Raised when an AI provider fails or is unavailable."""

    def __init__(self, message: str, *, provider: str = "", status_code: int | None = None) -> None:
        super().__init__(message)
        self.provider = provider
        self.status_code = status_code


@dataclass(slots=True)
class AIRequest:
    system_prompt: str
    user_prompt: str
    task_type: AITaskType = "strategy"
    lead_id: str | None = None
    temperature: float = 0.4
    max_tokens: int = 1200
    json_mode: bool = False


@dataclass(slots=True)
class AIResponse:
    text: str
    provider: str
    model: str
    latency_ms: int = 0
    prompt_tokens_est: int = 0
    completion_tokens_est: int = 0
    fallback_used: bool = False
    warnings: list[str] = field(default_factory=list)


def estimate_tokens(text: str) -> int:
    """Rough token estimate (~4 characters per token)."""
    if not text:
        return 0
    return max(1, len(text) // 4)


class AIProvider(Protocol):
    name: str
    model: str

    def is_configured(self) -> bool: ...
    async def generate(self, request: AIRequest) -> AIResponse: ...
    async def healthcheck(self) -> tuple[bool, int, str]: ...
