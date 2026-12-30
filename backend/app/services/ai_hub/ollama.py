"""Local Ollama /api/chat client using httpx."""

from __future__ import annotations

import time

import httpx

from app.services.ai_hub.base import (
    AIProviderError,
    AIRequest,
    AIResponse,
    estimate_tokens,
)


class OllamaProvider:
    name = "ollama"

    def __init__(
        self,
        *,
        base_url: str = "http://127.0.0.1:11434",
        model: str = "llama3.2",
        timeout_seconds: float = 45.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self._timeout = timeout_seconds
        self._transport = transport

    def is_configured(self) -> bool:
        return bool(self.base_url and self.model)

    async def generate(self, request: AIRequest) -> AIResponse:
        if not self.is_configured():
            raise AIProviderError("Ollama base_url/model not configured.", provider=self.name)

        payload: dict[str, object] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": request.system_prompt},
                {"role": "user", "content": request.user_prompt},
            ],
            "stream": False,
            "options": {"temperature": request.temperature},
        }
        if request.json_mode:
            payload["format"] = "json"

        start = time.monotonic()
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(self._timeout, connect=5.0),
                transport=self._transport,
            ) as client:
                resp = await client.post(f"{self.base_url}/api/chat", json=payload)
        except httpx.HTTPError as exc:
            raise AIProviderError(
                f"Ollama connection error: {exc}",
                provider=self.name,
            ) from exc

        latency_ms = int((time.monotonic() - start) * 1000)
        if resp.status_code >= 400:
            raise AIProviderError(
                f"Ollama returned HTTP {resp.status_code}: {resp.text[:300]}",
                provider=self.name,
                status_code=resp.status_code,
            )

        data = resp.json()
        message = data.get("message") or {}
        text = str(message.get("content") or data.get("response") or "").strip()
        if not text:
            raise AIProviderError("Ollama returned an empty response.", provider=self.name)

        prompt_tokens = int(data.get("prompt_eval_count") or estimate_tokens(request.system_prompt + request.user_prompt))
        completion_tokens = int(data.get("eval_count") or estimate_tokens(text))

        return AIResponse(
            text=text,
            provider=self.name,
            model=str(data.get("model") or self.model),
            latency_ms=latency_ms,
            prompt_tokens_est=prompt_tokens,
            completion_tokens_est=completion_tokens,
        )

    async def healthcheck(self) -> tuple[bool, int, str]:
        start = time.monotonic()
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(5.0, connect=2.0),
                transport=self._transport,
            ) as client:
                resp = await client.get(f"{self.base_url}/api/tags")
            latency_ms = int((time.monotonic() - start) * 1000)
            if resp.status_code >= 400:
                return False, latency_ms, f"HTTP {resp.status_code} from Ollama."
            models = [m.get("name", "") for m in (resp.json().get("models") or [])]
            if self.model and not any(self.model in m for m in models):
                return (
                    True,
                    latency_ms,
                    f"Ollama reachable, but model '{self.model}' not pulled yet.",
                )
            return True, latency_ms, f"Ollama online ({len(models)} model(s) available)."
        except httpx.HTTPError as exc:
            latency_ms = int((time.monotonic() - start) * 1000)
            return False, latency_ms, f"Ollama unreachable: {exc}"
