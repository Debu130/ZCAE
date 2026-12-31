"""Official ChatGPT SIWC OAuth provider backed by the public OpenAI Responses API.

Endpoints used exclusively:
- POST https://api.openai.com/v1/responses  (with `store: false` and `Authorization: Bearer <token>`)
- GET  https://api.openai.com/v1/models

SECURITY:
- NEVER calls internal `chatgpt.com/backend-api/*` endpoints.
- NEVER asks for or falls back to OpenAI API keys / paid API billing.
"""

from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.services.ai_hub.base import (
    AIProviderError,
    AIRequest,
    AIResponse,
    estimate_tokens,
)
from app.services.openai_oauth import (
    INELIGIBLE_PLANS,
    OpenAIOAuthError,
    OpenAIOAuthService,
)


def _extract_output_text(data: dict[str, Any]) -> str:
    """Extract assistant text from an OpenAI Responses API JSON payload."""
    if isinstance(data.get("output_text"), str) and data["output_text"].strip():
        return data["output_text"].strip()

    chunks: list[str] = []
    for item in data.get("output") or []:
        if not isinstance(item, dict):
            continue
        if item.get("type") == "message":
            for part in item.get("content") or []:
                if isinstance(part, dict) and part.get("type") in {"output_text", "text"}:
                    text = part.get("text")
                    if text:
                        chunks.append(str(text))
        elif item.get("text"):
            chunks.append(str(item["text"]))
    return "".join(chunks).strip()


def _format_responses_input(
    messages: list[dict[str, Any]],
    system_prompt: str | None = None,
) -> tuple[str | None, list[dict[str, Any]]]:
    """Convert chat messages to Responses API (instructions, input) format."""
    instructions_parts: list[str] = []
    if system_prompt and system_prompt.strip():
        instructions_parts.append(system_prompt.strip())

    input_items: list[dict[str, Any]] = []
    for msg in messages:
        role = str(msg.get("role") or "user").strip().lower()
        content = str(msg.get("content") or "")
        if not content:
            continue
        if role == "system":
            instructions_parts.append(content)
            continue
        if role not in {"user", "assistant"}:
            role = "user"
        input_items.append(
            {
                "role": role,
                "content": [
                    {
                        "type": "output_text" if role == "assistant" else "input_text",
                        "text": content,
                    }
                ],
            }
        )

    instructions = "\n\n".join(instructions_parts).strip() or None
    return instructions, input_items


def _map_http_error(resp: httpx.Response) -> AIProviderError:
    status_code = resp.status_code
    detail = ""
    code = ""
    try:
        body = resp.json()
        if isinstance(body, dict):
            err = body.get("error")
            if isinstance(err, dict):
                detail = str(err.get("message") or "")
                code = str(err.get("code") or err.get("type") or "")
            elif isinstance(err, str):
                detail = err
    except Exception:
        detail = (resp.text or "")[:300]

    detail_short = (detail or f"HTTP {status_code}")[:300]

    if status_code == 401:
        return AIProviderError(
            f"ChatGPT session expired or was revoked ({detail_short}). Please reconnect your ChatGPT account.",
            provider="chatgpt_oauth",
            status_code=401,
        )
    if status_code == 403:
        if "subscription_sharing" in code.lower() or "plan" in detail_short.lower():
            return AIProviderError(
                f"ChatGPT plan access denied ({detail_short}). Verify plan eligibility and ChatGPT Settings > Usage > App limits. ZCAE will NOT fall back to paid API billing.",
                provider="chatgpt_oauth",
                status_code=403,
            )
        return AIProviderError(
            f"ChatGPT authorization denied ({detail_short}). Ensure plan usage permission is granted.",
            provider="chatgpt_oauth",
            status_code=403,
        )
    if status_code == 429:
        return AIProviderError(
            f"ChatGPT plan usage limit or rate limit reached ({detail_short}). Try again later or switch AI provider. ZCAE will NOT fall back to paid API billing.",
            provider="chatgpt_oauth",
            status_code=429,
        )
    return AIProviderError(
        f"ChatGPT Responses API returned HTTP {status_code}: {detail_short}",
        provider="chatgpt_oauth",
        status_code=status_code,
    )


class ChatGPTOAuthProvider:
    """AIProvider adapter using a user's official OpenAI SIWC OAuth session."""

    name = "chatgpt_oauth"

    def __init__(
        self,
        *,
        oauth_service: OpenAIOAuthService,
        user_id: str,
        model: str | None = None,
        timeout_seconds: float = 60.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._oauth = oauth_service
        self.user_id = user_id
        self.model = (model or oauth_service.settings.openai_siwc_default_model or "gpt-5").strip()
        self._timeout = timeout_seconds
        self._transport = transport

    def is_configured(self) -> bool:
        return self._oauth.is_runtime_configured()

    async def _acquire_token_and_check_plan(self) -> str:
        try:
            token, conn = await self._oauth.get_valid_access_token(self.user_id)
        except OpenAIOAuthError as exc:
            raise AIProviderError(
                str(exc),
                provider=self.name,
                status_code=exc.status_code,
            ) from exc

        plan_type = str(conn.get("plan_type") or "").strip().lower()
        if plan_type in INELIGIBLE_PLANS:
            raise AIProviderError(
                "Your ChatGPT 'Free' plan is not eligible for plan-backed requests. "
                "ZCAE will NOT fall back to paid API-key billing. Upgrade to Go, Plus, Pro, or Business, "
                "or select another AI provider.",
                provider=self.name,
                status_code=403,
            )
        return token

    async def generate(self, request: AIRequest) -> AIResponse:
        return await self.generate_messages(
            messages=[{"role": "user", "content": request.user_prompt}],
            system_prompt=request.system_prompt,
            model=self.model,
            temperature=request.temperature,
            max_tokens=request.max_tokens,
        )

    async def generate_messages(
        self,
        *,
        messages: list[dict[str, Any]],
        system_prompt: str | None = None,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> AIResponse:
        token = await self._acquire_token_and_check_plan()
        selected_model = (model or self.model).strip()
        instructions, input_items = _format_responses_input(messages, system_prompt)
        url = f"{self._oauth.api_base_url}/responses"

        payload: dict[str, Any] = {
            "model": selected_model,
            "input": input_items,
            "store": False,
        }
        if instructions:
            payload["instructions"] = instructions
        if max_tokens is not None and max_tokens > 0:
            payload["max_output_tokens"] = int(max_tokens)
        if temperature is not None:
            payload["temperature"] = float(temperature)

        start = time.monotonic()
        resp = await self._post_with_retry(url, token, payload)
        latency_ms = int((time.monotonic() - start) * 1000)

        if resp.status_code >= 400:
            raise _map_http_error(resp)

        try:
            data = resp.json()
        except Exception as exc:
            raise AIProviderError(
                "ChatGPT Responses API returned invalid JSON.",
                provider=self.name,
                status_code=502,
            ) from exc

        text = _extract_output_text(data)
        if not text:
            raise AIProviderError(
                "ChatGPT returned an empty response.",
                provider=self.name,
            )

        usage = data.get("usage") or {}
        prompt_text = (instructions or "") + " ".join(str(m.get("content") or "") for m in messages)
        prompt_tokens = int(usage.get("input_tokens") or estimate_tokens(prompt_text))
        completion_tokens = int(usage.get("output_tokens") or estimate_tokens(text))

        return AIResponse(
            text=text,
            provider=self.name,
            model=str(data.get("model") or selected_model),
            latency_ms=latency_ms,
            prompt_tokens_est=prompt_tokens,
            completion_tokens_est=completion_tokens,
        )

    async def _post_with_retry(
        self,
        url: str,
        token: str,
        payload: dict[str, Any],
    ) -> httpx.Response:
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(self._timeout, connect=5.0),
                transport=self._transport,
            ) as client:
                resp = await client.post(url, headers=headers, json=payload)
        except httpx.TimeoutException as exc:
            raise AIProviderError(
                "ChatGPT request timed out. Please retry.",
                provider=self.name,
                status_code=504,
            ) from exc
        except httpx.HTTPError as exc:
            raise AIProviderError(
                f"ChatGPT network error: {exc}",
                provider=self.name,
                status_code=502,
            ) from exc

        if resp.status_code != 401:
            return resp

        # Retry once on 401 after serialized refresh.
        try:
            await self._oauth.refresh_tokens(self.user_id, force=True, observed_token=token)
            refreshed_token, _conn = await self._oauth.get_valid_access_token(self.user_id)
        except OpenAIOAuthError as exc:
            raise AIProviderError(
                str(exc),
                provider=self.name,
                status_code=401,
            ) from exc

        headers["Authorization"] = f"Bearer {refreshed_token}"
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(self._timeout, connect=5.0),
                transport=self._transport,
            ) as client:
                return await client.post(url, headers=headers, json=payload)
        except httpx.HTTPError as exc:
            raise AIProviderError(
                f"ChatGPT retry network error: {exc}",
                provider=self.name,
                status_code=502,
            ) from exc

    async def stream_messages(
        self,
        *,
        messages: list[dict[str, Any]],
        system_prompt: str | None = None,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> AsyncIterator[str]:
        """Stream assistant text deltas from `POST /v1/responses` with `stream: true, store: false`."""
        token = await self._acquire_token_and_check_plan()
        selected_model = (model or self.model).strip()
        instructions, input_items = _format_responses_input(messages, system_prompt)
        url = f"{self._oauth.api_base_url}/responses"

        payload: dict[str, Any] = {
            "model": selected_model,
            "input": input_items,
            "store": False,
            "stream": True,
        }
        if instructions:
            payload["instructions"] = instructions
        if max_tokens is not None and max_tokens > 0:
            payload["max_output_tokens"] = int(max_tokens)
        if temperature is not None:
            payload["temperature"] = float(temperature)

        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
        }

        emitted_any = False
        try:
            async with (
                httpx.AsyncClient(
                    timeout=httpx.Timeout(self._timeout, connect=5.0),
                    transport=self._transport,
                ) as client,
                client.stream("POST", url, headers=headers, json=payload) as resp,
            ):
                if resp.status_code == 401:
                    await resp.aread()
                    try:
                        await self._oauth.refresh_tokens(
                            self.user_id, force=True, observed_token=token
                        )
                        refreshed_token, _conn = await self._oauth.get_valid_access_token(
                            self.user_id
                        )
                    except OpenAIOAuthError as exc:
                        raise AIProviderError(
                            str(exc), provider=self.name, status_code=401
                        ) from exc
                    headers["Authorization"] = f"Bearer {refreshed_token}"
                    async with client.stream("POST", url, headers=headers, json=payload) as retry_resp:
                        if retry_resp.status_code >= 400:
                            await retry_resp.aread()
                            raise _map_http_error(retry_resp)
                        async for chunk in self._iter_sse_deltas(retry_resp):
                            emitted_any = True
                            yield chunk
                    return

                if resp.status_code >= 400:
                    await resp.aread()
                    raise _map_http_error(resp)

                async for chunk in self._iter_sse_deltas(resp):
                    emitted_any = True
                    yield chunk
        except AIProviderError:
            raise
        except httpx.TimeoutException as exc:
            raise AIProviderError(
                "ChatGPT stream timed out. Please retry.",
                provider=self.name,
                status_code=504,
            ) from exc
        except httpx.HTTPError as exc:
            raise AIProviderError(
                f"ChatGPT stream network error: {exc}",
                provider=self.name,
                status_code=502,
            ) from exc

        if not emitted_any:
            raise AIProviderError(
                "ChatGPT stream ended without returning any content.",
                provider=self.name,
            )

    @staticmethod
    async def _iter_sse_deltas(resp: httpx.Response) -> AsyncIterator[str]:
        event_type = ""
        async for raw_line in resp.aiter_lines():
            line = raw_line.strip()
            if not line:
                event_type = ""
                continue
            if line.startswith("event:"):
                event_type = line[6:].strip()
                continue
            if not line.startswith("data:"):
                continue
            data_str = line[5:].strip()
            if data_str == "[DONE]":
                break
            try:
                evt = json.loads(data_str)
            except Exception:
                continue
            if not isinstance(evt, dict):
                continue

            evt_name = str(evt.get("type") or event_type or "")
            if evt_name == "response.output_text.delta":
                delta = evt.get("delta")
                if delta:
                    yield str(delta)
            elif evt_name == "error":
                err = evt.get("error") or {}
                msg = (
                    err.get("message")
                    if isinstance(err, dict)
                    else str(evt.get("message") or err)
                )
                raise AIProviderError(
                    f"ChatGPT stream error: {msg or 'Unknown error'}",
                    provider="chatgpt_oauth",
                )

    async def healthcheck(self) -> tuple[bool, int, str]:
        start = time.monotonic()
        ok, models, status = await self._oauth.verify_connection(self.user_id)
        latency_ms = int((time.monotonic() - start) * 1000)
        if ok:
            return True, latency_ms, f"ChatGPT connected ({len(models)} models available)."
        return False, latency_ms, str(status.get("last_error") or f"ChatGPT status: {status.get('state')}")
