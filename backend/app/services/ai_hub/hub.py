"""Priority-ordered AI Hub orchestrator with circuit breaker cooldown & ai_runs telemetry."""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from app.config import Settings
from app.repositories.base import RepositorySet
from app.security.crypto import SecretVault
from app.services.ai_hub.base import (
    AIProvider,
    AIProviderError,
    AIRequest,
    AIResponse,
    estimate_tokens,
)
from app.services.ai_hub.gemini import GeminiProvider
from app.services.ai_hub.ollama import OllamaProvider
from app.services.ai_hub.openai_compat import OpenAICompatProvider

DEFAULT_FALLBACK_ORDER = ["ollama", "gemini", "groq", "openrouter", "custom_openai"]

PROVIDER_SECRET_KEYS = {
    "gemini": "gemini_api_key",
    "groq": "groq_api_key",
    "openrouter": "openrouter_api_key",
    "custom_openai": "custom_openai_api_key",
}

DEFAULT_MODELS = {
    "ollama": "llama3.2",
    "gemini": "gemini-2.0-flash",
    "groq": "llama-3.3-70b-versatile",
    "openrouter": "meta-llama/llama-3.3-70b-instruct:free",
    "custom_openai": "gpt-4o-mini",
}

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


class AIHub:
    """Routes AI generation requests across configured providers with cooldown & DB telemetry."""

    def __init__(
        self,
        *,
        repos: RepositorySet,
        vault: SecretVault,
        settings: Settings,
        cooldown_seconds: float = 120.0,
        providers_override: dict[str, AIProvider] | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.repos = repos
        self.vault = vault
        self.settings = settings
        self.cooldown_seconds = cooldown_seconds
        self._providers_override = providers_override
        self._transport = transport
        self._cooldowns: dict[str, float] = {}
        self._last_errors: dict[str, str] = {}

    def _is_in_cooldown(self, name: str) -> bool:
        until = self._cooldowns.get(name, 0.0)
        return time.monotonic() < until

    def _cooldown_iso(self, name: str) -> str | None:
        until = self._cooldowns.get(name, 0.0)
        remaining = until - time.monotonic()
        if remaining <= 0:
            return None
        return (datetime.now(UTC) + timedelta(seconds=remaining)).isoformat()

    def _mark_failure(self, name: str, error: str) -> None:
        self._cooldowns[name] = time.monotonic() + self.cooldown_seconds
        self._last_errors[name] = error[:400]

    def _clear_failure(self, name: str) -> None:
        self._cooldowns.pop(name, None)
        self._last_errors.pop(name, None)

    async def _decrypt_secret(self, key: str) -> str:
        pair = await self.repos.settings.get_secret_ciphertext(key)
        if not pair:
            return ""
        ciphertext, _hint = pair
        try:
            return self.vault.decrypt(ciphertext)
        except Exception:
            return ""

    async def get_fallback_order(self) -> list[str]:
        stored = await self.repos.settings.get("ai_fallback_order")
        if isinstance(stored, list) and stored:
            return [str(item).strip().lower() for item in stored if str(item).strip()]
        return list(DEFAULT_FALLBACK_ORDER)

    async def build_providers(self) -> dict[str, AIProvider]:
        if self._providers_override is not None:
            return dict(self._providers_override)

        cfg = await self.repos.settings.get_all()
        ollama_url = str(cfg.get("ollama_base_url") or self.settings.ollama_base_url)
        ollama_model = str(cfg.get("ollama_model") or self.settings.ollama_default_model or DEFAULT_MODELS["ollama"])
        gemini_model = str(cfg.get("gemini_model") or DEFAULT_MODELS["gemini"])
        groq_model = str(cfg.get("groq_model") or DEFAULT_MODELS["groq"])
        openrouter_model = str(cfg.get("openrouter_model") or DEFAULT_MODELS["openrouter"])
        custom_url = str(cfg.get("custom_openai_base_url") or "")
        custom_model = str(cfg.get("custom_openai_model") or DEFAULT_MODELS["custom_openai"])

        gemini_key = await self._decrypt_secret(PROVIDER_SECRET_KEYS["gemini"])
        groq_key = await self._decrypt_secret(PROVIDER_SECRET_KEYS["groq"])
        openrouter_key = await self._decrypt_secret(PROVIDER_SECRET_KEYS["openrouter"])
        custom_key = await self._decrypt_secret(PROVIDER_SECRET_KEYS["custom_openai"])

        return {
            "ollama": OllamaProvider(
                base_url=ollama_url,
                model=ollama_model,
                transport=self._transport,
            ),
            "gemini": GeminiProvider(
                api_key=gemini_key,
                model=gemini_model,
                transport=self._transport,
            ),
            "groq": OpenAICompatProvider(
                name="groq",
                base_url=GROQ_BASE_URL,
                api_key=groq_key,
                model=groq_model,
                transport=self._transport,
            ),
            "openrouter": OpenAICompatProvider(
                name="openrouter",
                base_url=OPENROUTER_BASE_URL,
                api_key=openrouter_key,
                model=openrouter_model,
                extra_headers={"X-Title": "Zero-Cost AI Executive"},
                transport=self._transport,
            ),
            "custom_openai": OpenAICompatProvider(
                name="custom_openai",
                base_url=custom_url,
                api_key=custom_key,
                model=custom_model,
                transport=self._transport,
            ),
        }

    async def get_providers_status(self) -> dict[str, Any]:
        order = await self.get_fallback_order()
        providers = await self.build_providers()
        secret_meta = await self.repos.settings.list_secret_metadata()

        items: list[dict[str, Any]] = []
        ordered_names = list(dict.fromkeys([*order, *DEFAULT_FALLBACK_ORDER]))
        for name in ordered_names:
            prov = providers.get(name)
            if prov is None:
                continue
            secret_key = PROVIDER_SECRET_KEYS.get(name)
            meta = secret_meta.get(secret_key) if secret_key else None
            base_url = getattr(prov, "base_url", None)
            items.append(
                {
                    "name": name,
                    "enabled": name in order,
                    "configured": prov.is_configured(),
                    "model": prov.model,
                    "base_url": base_url,
                    "has_api_key": bool(meta),
                    "api_key_hint": str(meta.get("hint", "")) if meta else "",
                    "cooldown_until": self._cooldown_iso(name),
                    "last_error": self._last_errors.get(name),
                }
            )
        return {"fallback_order": order, "providers": items}

    async def test_provider(self, name: str) -> dict[str, Any]:
        providers = await self.build_providers()
        prov = providers.get(name)
        if prov is None:
            return {
                "provider": name,
                "ok": False,
                "latency_ms": 0,
                "model": "",
                "message": f"Unknown provider '{name}'.",
            }
        ok, latency_ms, message = await prov.healthcheck()
        if ok:
            self._clear_failure(name)
        else:
            self._mark_failure(name, message)
        return {
            "provider": name,
            "ok": ok,
            "latency_ms": latency_ms,
            "model": prov.model,
            "message": message,
        }

    async def generate(
        self,
        request: AIRequest,
        *,
        fallback_text: str | None = None,
    ) -> AIResponse:
        """Try providers in priority order; log every attempt to ai_runs; degrade gracefully."""
        order = await self.get_fallback_order()
        providers = await self.build_providers()
        warnings: list[str] = []
        attempted = 0

        for name in order:
            prov = providers.get(name)
            if prov is None or not prov.is_configured():
                continue
            if self._is_in_cooldown(name):
                warnings.append(f"skipped_{name}_cooldown")
                continue

            attempted += 1
            start = time.monotonic()
            try:
                response = await prov.generate(request)
                self._clear_failure(name)
                response.fallback_used = attempted > 1
                response.warnings.extend(warnings)
                await self.repos.analytics.log_ai_run(
                    {
                        "provider": response.provider,
                        "model": response.model,
                        "task_type": request.task_type,
                        "lead_id": request.lead_id,
                        "status": "fallback" if response.fallback_used else "success",
                        "latency_ms": response.latency_ms,
                        "prompt_tokens_est": response.prompt_tokens_est,
                        "completion_tokens_est": response.completion_tokens_est,
                        "error_message": None,
                    }
                )
                return response
            except (AIProviderError, Exception) as exc:
                latency_ms = int((time.monotonic() - start) * 1000)
                err_msg = str(exc)[:400]
                self._mark_failure(name, err_msg)
                warnings.append(f"{name}_failed: {err_msg}")
                await self.repos.analytics.log_ai_run(
                    {
                        "provider": name,
                        "model": prov.model,
                        "task_type": request.task_type,
                        "lead_id": request.lead_id,
                        "status": "failed",
                        "latency_ms": latency_ms,
                        "prompt_tokens_est": estimate_tokens(request.system_prompt + request.user_prompt),
                        "completion_tokens_est": 0,
                        "error_message": err_msg,
                    }
                )

        # Graceful deterministic fallback when all providers are unavailable.
        warnings.append("all_providers_unavailable: used deterministic fallback / manual handoff")
        safe_fallback = fallback_text
        if safe_fallback is None:
            safe_fallback = json.dumps(
                {
                    "status": "manual_handoff_required",
                    "message": "No AI provider is currently available. Use Manual Handoff (ChatGPT/Gemini) or configure Ollama / free-tier API keys.",
                }
            )
        await self.repos.analytics.log_ai_run(
            {
                "provider": "manual_fallback",
                "model": "deterministic-template",
                "task_type": request.task_type,
                "lead_id": request.lead_id,
                "status": "fallback",
                "latency_ms": 0,
                "prompt_tokens_est": estimate_tokens(request.system_prompt + request.user_prompt),
                "completion_tokens_est": estimate_tokens(safe_fallback),
                "error_message": "; ".join(warnings)[:400],
            }
        )
        return AIResponse(
            text=safe_fallback,
            provider="manual_fallback",
            model="deterministic-template",
            latency_ms=0,
            prompt_tokens_est=estimate_tokens(request.system_prompt + request.user_prompt),
            completion_tokens_est=estimate_tokens(safe_fallback),
            fallback_used=True,
            warnings=warnings,
        )
