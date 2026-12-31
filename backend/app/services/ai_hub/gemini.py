"""Google AI Studio Gemini free-tier REST client using httpx."""

from __future__ import annotations

import time

import httpx

from app.services.ai_hub.base import (
    AIProviderError,
    AIRequest,
    AIResponse,
    estimate_tokens,
)

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta"


class GeminiProvider:
    name = "gemini"

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "gemini-2.0-flash",
        timeout_seconds: float = 30.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.api_key = (api_key or "").strip()
        self.model = model
        self._timeout = timeout_seconds
        self._transport = transport

    def is_configured(self) -> bool:
        return bool(self.api_key and self.model)

    async def generate(self, request: AIRequest) -> AIResponse:
        if not self.is_configured():
            raise AIProviderError("Gemini API key not configured.", provider=self.name)

        url = f"{GEMINI_API_BASE}/models/{self.model}:generateContent"
        generation_config: dict[str, object] = {
            "temperature": request.temperature,
            "maxOutputTokens": request.max_tokens,
        }
        if request.json_mode:
            generation_config["responseMimeType"] = "application/json"

        payload: dict[str, object] = {
            "system_instruction": {"parts": [{"text": request.system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": request.user_prompt}]}],
            "generationConfig": generation_config,
        }

        start = time.monotonic()
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(self._timeout, connect=5.0),
                transport=self._transport,
            ) as client:
                resp = await client.post(
                    url,
                    headers={"x-goog-api-key": self.api_key},
                    json=payload,
                )
        except httpx.HTTPError as exc:
            raise AIProviderError(f"Gemini request error: {exc}", provider=self.name) from exc

        latency_ms = int((time.monotonic() - start) * 1000)
        if resp.status_code >= 400:
            raise AIProviderError(
                f"Gemini returned HTTP {resp.status_code}: {resp.text[:300]}",
                provider=self.name,
                status_code=resp.status_code,
            )

        data = resp.json()
        candidates = data.get("candidates") or []
        parts: list[str] = []
        if candidates:
            content = candidates[0].get("content") or {}
            for part in content.get("parts") or []:
                if isinstance(part, dict) and part.get("text"):
                    parts.append(str(part["text"]))
        text = "\n".join(parts).strip()
        if not text:
            raise AIProviderError("Gemini returned an empty response.", provider=self.name)

        usage = data.get("usageMetadata") or {}
        prompt_tokens = int(
            usage.get("promptTokenCount") or estimate_tokens(request.system_prompt + request.user_prompt)
        )
        completion_tokens = int(usage.get("candidatesTokenCount") or estimate_tokens(text))

        return AIResponse(
            text=text,
            provider=self.name,
            model=self.model,
            latency_ms=latency_ms,
            prompt_tokens_est=prompt_tokens,
            completion_tokens_est=completion_tokens,
        )

    async def healthcheck(self) -> tuple[bool, int, str]:
        if not self.is_configured():
            return False, 0, "Gemini API key not configured."
        start = time.monotonic()
        try:
            resp = await self.generate(
                AIRequest(
                    system_prompt="Reply with OK.",
                    user_prompt="ping",
                    task_type="classify",
                    temperature=0.0,
                    max_tokens=16,
                )
            )
            return True, resp.latency_ms, f"Gemini reachable ({self.model})."
        except AIProviderError as exc:
            latency_ms = int((time.monotonic() - start) * 1000)
            return False, latency_ms, str(exc)
