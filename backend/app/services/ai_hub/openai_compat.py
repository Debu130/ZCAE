"""Shared OpenAI-compatible /chat/completions client for Groq, OpenRouter, and custom endpoints."""

from __future__ import annotations

import time

import httpx

from app.security.ssrf import SSRFError, validate_ai_base_url
from app.services.ai_hub.base import (
    AIProviderError,
    AIRequest,
    AIResponse,
    estimate_tokens,
)


class OpenAICompatProvider:
    def __init__(
        self,
        *,
        name: str,
        base_url: str,
        api_key: str,
        model: str,
        timeout_seconds: float = 30.0,
        extra_headers: dict[str, str] | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.name = name
        self.base_url = (base_url or "").rstrip("/")
        self.api_key = (api_key or "").strip()
        self.model = model
        self._timeout = timeout_seconds
        self._extra_headers = dict(extra_headers or {})
        self._transport = transport

    def is_configured(self) -> bool:
        return bool(self.base_url and self.api_key and self.model)

    async def generate(self, request: AIRequest) -> AIResponse:
        if not self.is_configured():
            raise AIProviderError(f"Provider '{self.name}' is not fully configured.", provider=self.name)

        try:
            safe_base = validate_ai_base_url(
                self.base_url,
                allow_loopback=True,
                resolve_dns=(self._transport is None),
            )
        except SSRFError as exc:
            raise AIProviderError(
                f"{self.name} base URL blocked by SSRF policy: {exc}",
                provider=self.name,
            ) from exc

        url = f"{safe_base}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            **self._extra_headers,
        }
        payload: dict[str, object] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": request.system_prompt},
                {"role": "user", "content": request.user_prompt},
            ],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
        }
        if request.json_mode:
            payload["response_format"] = {"type": "json_object"}

        start = time.monotonic()
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(self._timeout, connect=5.0),
                transport=self._transport,
            ) as client:
                resp = await client.post(url, headers=headers, json=payload)
        except httpx.HTTPError as exc:
            raise AIProviderError(
                f"{self.name} request error: {exc}",
                provider=self.name,
            ) from exc

        latency_ms = int((time.monotonic() - start) * 1000)
        if resp.status_code >= 400:
            raise AIProviderError(
                f"{self.name} returned HTTP {resp.status_code}: {resp.text[:300]}",
                provider=self.name,
                status_code=resp.status_code,
            )

        data = resp.json()
        choices = data.get("choices") or []
        text = ""
        if choices:
            message = choices[0].get("message") or {}
            text = str(message.get("content") or "").strip()
        if not text:
            raise AIProviderError(f"{self.name} returned an empty response.", provider=self.name)

        usage = data.get("usage") or {}
        prompt_tokens = int(
            usage.get("prompt_tokens") or estimate_tokens(request.system_prompt + request.user_prompt)
        )
        completion_tokens = int(usage.get("completion_tokens") or estimate_tokens(text))

        return AIResponse(
            text=text,
            provider=self.name,
            model=str(data.get("model") or self.model),
            latency_ms=latency_ms,
            prompt_tokens_est=prompt_tokens,
            completion_tokens_est=completion_tokens,
        )

    async def healthcheck(self) -> tuple[bool, int, str]:
        if not self.is_configured():
            return False, 0, f"Provider '{self.name}' is not configured (missing API key or base URL)."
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
            return True, resp.latency_ms, f"{self.name} reachable ({self.model})."
        except AIProviderError as exc:
            latency_ms = int((time.monotonic() - start) * 1000)
            return False, latency_ms, str(exc)
