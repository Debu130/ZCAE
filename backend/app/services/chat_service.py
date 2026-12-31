"""Per-user in-app AI chat service supporting conversation history, retries, and SSE streaming."""

from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator
from typing import Any
from urllib.parse import quote

from app.repositories.base import RepositorySet
from app.services.ai_hub.base import AIProviderError, AIRequest, estimate_tokens
from app.services.ai_hub.chatgpt_oauth import ChatGPTOAuthProvider
from app.services.ai_hub.hub import ALL_PROVIDER_NAMES, AIHub
from app.services.openai_oauth import ChatGPTOAuthState

DEFAULT_CHAT_SYSTEM_PROMPT = (
    "You are the user's helpful AI assistant inside ZCAE (Zero-Cost AI Executive). "
    "Answer clearly, accurately, and concisely. Never claim to perform actions or control "
    "application features unless explicitly given a tool result."
)


class ChatServiceError(RuntimeError):
    """Structured error for chat operations."""

    def __init__(self, message: str, *, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def _derive_title(message: str) -> str:
    clean = " ".join((message or "").strip().split())
    if not clean:
        return "New chat"
    if len(clean) <= 60:
        return clean
    return f"{clean[:57].rstrip()}..."


def _format_sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _flatten_history_prompt(history: list[dict[str, Any]]) -> str:
    """Format multi-turn conversation history for single-prompt provider adapters."""
    if len(history) == 1 and history[0].get("role") == "user":
        return str(history[0].get("content") or "")
    lines: list[str] = []
    for msg in history:
        role = str(msg.get("role") or "user").capitalize()
        content = str(msg.get("content") or "").strip()
        if content:
            lines.append(f"{role}: {content}")
    return "\n\n".join(lines)


class ChatService:
    """Orchestrates strictly user-isolated conversations routed to the selected AI provider."""

    def __init__(self, *, repos: RepositorySet, ai_hub: AIHub) -> None:
        self.repos = repos
        self.ai_hub = ai_hub

    async def _resolve_provider_name(
        self,
        user_id: str,
        requested: str | None,
        conv_provider: str | None = None,
    ) -> str:
        if requested and requested.strip():
            norm = requested.strip().lower()
            if norm not in ALL_PROVIDER_NAMES:
                raise ChatServiceError(
                    f"Unknown AI provider '{requested}'.",
                    status_code=400,
                )
            return norm

        if conv_provider and conv_provider.strip():
            norm = conv_provider.strip().lower()
            if norm in ALL_PROVIDER_NAMES:
                return norm

        user = await self.repos.users.get(user_id)
        if user and user.get("preferred_ai_provider"):
            pref = str(user["preferred_ai_provider"]).strip().lower()
            if pref in ALL_PROVIDER_NAMES:
                return pref

        # Default to chatgpt_oauth if connected with plan usage scope, otherwise first configured hub provider.
        if self.ai_hub.oauth_service is not None:
            st = await self.ai_hub.oauth_service.get_status(user_id)
            if (
                st.get("state") == ChatGPTOAuthState.CONNECTED.value
                and bool(st.get("has_plan_usage_scope"))
            ):
                return "chatgpt_oauth"

        order = await self.ai_hub.get_fallback_order()
        return order[0] if order else "ollama"

    async def _prepare_turn(
        self,
        *,
        user_id: str,
        conversation_id: str | None,
        provider_override: str | None,
        model_override: str | None,
        message: str,
        system_prompt: str | None,
        retry_message_id: str | None,
    ) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]], str, str | None]:
        """Ensure conversation ownership, create/reuse user message, and return turn context."""
        if conversation_id:
            conv = await self.repos.conversations.get_conversation(user_id, conversation_id)
            if conv is None:
                raise ChatServiceError("Conversation not found.", status_code=404)
        else:
            initial_provider = await self._resolve_provider_name(user_id, provider_override)
            conv = await self.repos.conversations.create_conversation(
                {
                    "user_id": user_id,
                    "title": _derive_title(message),
                    "provider": initial_provider,
                    "model": model_override,
                    "system_prompt": system_prompt,
                }
            )

        provider_name = await self._resolve_provider_name(
            user_id,
            provider_override,
            conv.get("provider"),
        )
        effective_model = (model_override or conv.get("model") or None)
        if conv.get("provider") != provider_name or (model_override and conv.get("model") != model_override):
            updated_conv = await self.repos.conversations.update_conversation(
                user_id,
                conv["id"],
                {"provider": provider_name, "model": effective_model},
            )
            if updated_conv is not None:
                conv = updated_conv

        if retry_message_id:
            existing_msg = await self.repos.conversations.get_message(user_id, retry_message_id)
            if existing_msg is None or existing_msg["conversation_id"] != conv["id"]:
                raise ChatServiceError("Message to retry not found.", status_code=404)
            if existing_msg["role"] == "user":
                user_msg = existing_msg
            else:
                # Retrying a failed assistant message: keep original user prompt right before it.
                all_msgs = await self.repos.conversations.list_messages(user_id, conv["id"])
                user_msg = next(
                    (m for m in reversed(all_msgs) if m["role"] == "user"),
                    existing_msg,
                )
        else:
            user_msg = await self.repos.conversations.add_message(
                {
                    "conversation_id": conv["id"],
                    "user_id": user_id,
                    "role": "user",
                    "content": message.strip(),
                    "provider": provider_name,
                    "model": effective_model,
                    "status": "completed",
                }
            )

        raw_history = await self.repos.conversations.list_messages(user_id, conv["id"], limit=100)
        history = [
            {"role": m["role"], "content": m["content"]}
            for m in raw_history
            if m["status"] == "completed" and m["role"] in {"system", "user", "assistant"}
        ]
        # Guarantee the latest user message is included in history.
        if not history or history[-1]["content"] != user_msg["content"]:
            history.append({"role": "user", "content": user_msg["content"]})

        effective_sys = system_prompt or conv.get("system_prompt") or DEFAULT_CHAT_SYSTEM_PROMPT
        return conv, user_msg, history, provider_name, effective_sys

    async def send_message(
        self,
        *,
        user_id: str,
        conversation_id: str | None,
        provider: str | None,
        model: str | None,
        message: str,
        system_prompt: str | None = None,
        retry_message_id: str | None = None,
    ) -> dict[str, Any]:
        """Route a chat turn strictly to the selected provider (NEVER silently falling back to paid APIs)."""
        conv, user_msg, history, provider_name, effective_sys = await self._prepare_turn(
            user_id=user_id,
            conversation_id=conversation_id,
            provider_override=provider,
            model_override=model,
            message=message,
            system_prompt=system_prompt,
            retry_message_id=retry_message_id,
        )

        effective_model = model or conv.get("model")

        if provider_name == "manual_handoff":
            prompt_text = f"{effective_sys}\n\n{_flatten_history_prompt(history)}"
            encoded = quote(prompt_text[:1500], safe="")
            handoff_text = (
                "Manual handoff prepared. Open your preferred AI in a browser tab with this prompt:\n\n"
                f"- ChatGPT: https://chatgpt.com/?q={encoded}\n"
                f"- Gemini: https://gemini.google.com/app?q={encoded}"
            )
            assistant_msg = await self.repos.conversations.add_message(
                {
                    "conversation_id": conv["id"],
                    "user_id": user_id,
                    "role": "assistant",
                    "content": handoff_text,
                    "provider": "manual_handoff",
                    "model": "external-browser",
                    "status": "completed",
                    "latency_ms": 0,
                }
            )
            return {
                "conversation": conv,
                "user_message": user_msg,
                "assistant_message": assistant_msg,
                "provider": "manual_handoff",
                "model": "external-browser",
                "latency_ms": 0,
            }

        prov = await self.ai_hub.build_provider_for_user(
            provider_name, user_id, model=effective_model
        )
        if prov is None:
            raise ChatServiceError(
                f"Provider '{provider_name}' is not available on this server.",
                status_code=400,
            )

        start = time.monotonic()
        try:
            if isinstance(prov, ChatGPTOAuthProvider):
                resp = await prov.generate_messages(
                    messages=history,
                    system_prompt=effective_sys,
                    model=effective_model,
                )
            else:
                if not prov.is_configured():
                    raise AIProviderError(
                        f"Provider '{provider_name}' is not configured. Configure it in Settings > AI Hub.",
                        provider=provider_name,
                        status_code=400,
                    )
                resp = await prov.generate(
                    AIRequest(
                        system_prompt=effective_sys,
                        user_prompt=_flatten_history_prompt(history),
                        task_type="reply",
                    )
                )
        except AIProviderError as exc:
            latency_ms = int((time.monotonic() - start) * 1000)
            err_msg = str(exc)
            retry_assistant_id: str | None = None
            if retry_message_id:
                existing_retry = await self.repos.conversations.get_message(user_id, retry_message_id)
                if (
                    existing_retry is not None
                    and existing_retry["conversation_id"] == conv["id"]
                    and existing_retry["role"] == "assistant"
                    and existing_retry["status"] == "failed"
                ):
                    retry_assistant_id = existing_retry["id"]
            if retry_assistant_id:
                await self.repos.conversations.update_message(
                    user_id,
                    retry_assistant_id,
                    {
                        "content": "",
                        "provider": provider_name,
                        "model": effective_model or prov.model,
                        "status": "failed",
                        "error_message": err_msg[:500],
                        "latency_ms": latency_ms,
                    },
                )
            else:
                await self.repos.conversations.add_message(
                    {
                        "conversation_id": conv["id"],
                        "user_id": user_id,
                        "role": "assistant",
                        "content": "",
                        "provider": provider_name,
                        "model": effective_model or prov.model,
                        "status": "failed",
                        "error_message": err_msg[:500],
                        "latency_ms": latency_ms,
                    }
                )
            await self.repos.analytics.log_ai_run(
                {
                    "provider": provider_name,
                    "model": effective_model or prov.model,
                    "task_type": "reply",
                    "lead_id": None,
                    "status": "failed",
                    "latency_ms": latency_ms,
                    "prompt_tokens_est": estimate_tokens(_flatten_history_prompt(history)),
                    "completion_tokens_est": 0,
                    "error_message": err_msg[:400],
                }
            )
            raise ChatServiceError(err_msg, status_code=exc.status_code or 502) from exc

        assistant_msg = await self.repos.conversations.add_message(
            {
                "conversation_id": conv["id"],
                "user_id": user_id,
                "role": "assistant",
                "content": resp.text,
                "provider": resp.provider,
                "model": resp.model,
                "status": "completed",
                "latency_ms": resp.latency_ms,
            }
        )
        await self.repos.analytics.log_ai_run(
            {
                "provider": resp.provider,
                "model": resp.model,
                "task_type": "reply",
                "lead_id": None,
                "status": "success",
                "latency_ms": resp.latency_ms,
                "prompt_tokens_est": resp.prompt_tokens_est,
                "completion_tokens_est": resp.completion_tokens_est,
                "error_message": None,
            }
        )
        return {
            "conversation": conv,
            "user_message": user_msg,
            "assistant_message": assistant_msg,
            "provider": resp.provider,
            "model": resp.model,
            "latency_ms": resp.latency_ms,
        }

    async def stream_message(
        self,
        *,
        user_id: str,
        conversation_id: str | None,
        provider: str | None,
        model: str | None,
        message: str,
        system_prompt: str | None = None,
        retry_message_id: str | None = None,
    ) -> AsyncIterator[str]:
        """Yield SSE events (`meta`, `delta`, `done`, `error`) while persisting full history."""
        try:
            conv, user_msg, history, provider_name, effective_sys = await self._prepare_turn(
                user_id=user_id,
                conversation_id=conversation_id,
                provider_override=provider,
                model_override=model,
                message=message,
                system_prompt=system_prompt,
                retry_message_id=retry_message_id,
            )
        except ChatServiceError as exc:
            yield _format_sse("error", {"message": str(exc), "status_code": exc.status_code})
            return

        effective_model = model or conv.get("model")
        assistant_msg: dict | None = None
        if retry_message_id:
            existing_retry = await self.repos.conversations.get_message(user_id, retry_message_id)
            if (
                existing_retry is not None
                and existing_retry["conversation_id"] == conv["id"]
                and existing_retry["role"] == "assistant"
                and existing_retry["status"] == "failed"
            ):
                assistant_msg = await self.repos.conversations.update_message(
                    user_id,
                    existing_retry["id"],
                    {
                        "content": "",
                        "provider": provider_name,
                        "model": effective_model,
                        "status": "streaming",
                        "error_message": None,
                        "latency_ms": None,
                    },
                )
        if assistant_msg is None:
            assistant_msg = await self.repos.conversations.add_message(
                {
                    "conversation_id": conv["id"],
                    "user_id": user_id,
                    "role": "assistant",
                    "content": "",
                    "provider": provider_name,
                    "model": effective_model,
                    "status": "streaming",
                }
            )
        yield _format_sse(
            "meta",
            {
                "conversation_id": conv["id"],
                "user_message_id": user_msg["id"],
                "assistant_message_id": assistant_msg["id"],
                "provider": provider_name,
                "model": effective_model,
            },
        )

        start = time.monotonic()
        accumulated: list[str] = []

        if provider_name == "manual_handoff":
            prompt_text = f"{effective_sys}\n\n{_flatten_history_prompt(history)}"
            encoded = quote(prompt_text[:1500], safe="")
            text = (
                "Manual handoff prepared:\n\n"
                f"- ChatGPT: https://chatgpt.com/?q={encoded}\n"
                f"- Gemini: https://gemini.google.com/app?q={encoded}"
            )
            accumulated.append(text)
            yield _format_sse("delta", {"text": text})
            updated = await self.repos.conversations.update_message(
                user_id,
                assistant_msg["id"],
                {"content": text, "status": "completed", "latency_ms": 0},
            )
            yield _format_sse(
                "done",
                {
                    "conversation_id": conv["id"],
                    "assistant_message": updated,
                    "provider": "manual_handoff",
                    "model": "external-browser",
                    "latency_ms": 0,
                },
            )
            return

        prov = await self.ai_hub.build_provider_for_user(
            provider_name, user_id, model=effective_model
        )
        if prov is None:
            err = f"Provider '{provider_name}' is not available."
            await self.repos.conversations.update_message(
                user_id,
                assistant_msg["id"],
                {"status": "failed", "error_message": err},
            )
            yield _format_sse("error", {"message": err, "status_code": 400})
            return

        try:
            if isinstance(prov, ChatGPTOAuthProvider):
                async for delta in prov.stream_messages(
                    messages=history,
                    system_prompt=effective_sys,
                    model=effective_model,
                ):
                    accumulated.append(delta)
                    yield _format_sse("delta", {"text": delta})
            else:
                if not prov.is_configured():
                    raise AIProviderError(
                        f"Provider '{provider_name}' is not configured.",
                        provider=provider_name,
                        status_code=400,
                    )
                resp = await prov.generate(
                    AIRequest(
                        system_prompt=effective_sys,
                        user_prompt=_flatten_history_prompt(history),
                        task_type="reply",
                    )
                )
                accumulated.append(resp.text)
                yield _format_sse("delta", {"text": resp.text})
        except AIProviderError as exc:
            latency_ms = int((time.monotonic() - start) * 1000)
            err_msg = str(exc)
            await self.repos.conversations.update_message(
                user_id,
                assistant_msg["id"],
                {
                    "content": "".join(accumulated),
                    "status": "failed",
                    "error_message": err_msg[:500],
                    "latency_ms": latency_ms,
                },
            )
            await self.repos.analytics.log_ai_run(
                {
                    "provider": provider_name,
                    "model": effective_model or prov.model,
                    "task_type": "reply",
                    "lead_id": None,
                    "status": "failed",
                    "latency_ms": latency_ms,
                    "prompt_tokens_est": estimate_tokens(_flatten_history_prompt(history)),
                    "completion_tokens_est": estimate_tokens("".join(accumulated)),
                    "error_message": err_msg[:400],
                }
            )
            yield _format_sse(
                "error",
                {
                    "message": err_msg,
                    "status_code": exc.status_code or 502,
                    "assistant_message_id": assistant_msg["id"],
                },
            )
            return

        latency_ms = int((time.monotonic() - start) * 1000)
        full_text = "".join(accumulated)
        updated = await self.repos.conversations.update_message(
            user_id,
            assistant_msg["id"],
            {
                "content": full_text,
                "status": "completed",
                "model": effective_model or prov.model,
                "latency_ms": latency_ms,
            },
        )
        await self.repos.analytics.log_ai_run(
            {
                "provider": provider_name,
                "model": effective_model or prov.model,
                "task_type": "reply",
                "lead_id": None,
                "status": "success",
                "latency_ms": latency_ms,
                "prompt_tokens_est": estimate_tokens(_flatten_history_prompt(history)),
                "completion_tokens_est": estimate_tokens(full_text),
                "error_message": None,
            }
        )
        yield _format_sse(
            "done",
            {
                "conversation_id": conv["id"],
                "assistant_message": updated,
                "provider": provider_name,
                "model": effective_model or prov.model,
                "latency_ms": latency_ms,
            },
        )
