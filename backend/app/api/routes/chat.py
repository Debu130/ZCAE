"""Per-user in-app AI conversation and chat API routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse

from app.dependencies import (
    get_chat_service,
    get_current_user,
    get_repos,
)
from app.repositories.base import RepositorySet
from app.schemas.chat import (
    ChatMessageResponse,
    ChatSendRequest,
    ChatSendResponse,
    ConversationCreateRequest,
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationResponse,
)
from app.services.chat_service import ChatService, ChatServiceError

router = APIRouter(prefix="/ai", tags=["ai-chat"])


@router.get("/conversations", response_model=ConversationListResponse)
async def list_conversations(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: dict[str, Any] = Depends(get_current_user),
    repos: RepositorySet = Depends(get_repos),
) -> ConversationListResponse:
    items, total = await repos.conversations.list_conversations(
        current_user["id"], limit=limit, offset=offset
    )
    return ConversationListResponse(
        items=[ConversationResponse(**c) for c in items],
        total=total,
    )


@router.post("/conversations", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    payload: ConversationCreateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    repos: RepositorySet = Depends(get_repos),
) -> ConversationResponse:
    conv = await repos.conversations.create_conversation(
        {
            "user_id": current_user["id"],
            "title": payload.title or "New chat",
            "provider": payload.provider,
            "model": payload.model,
            "system_prompt": payload.system_prompt,
        }
    )
    return ConversationResponse(**conv)


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailResponse)
async def get_conversation(
    conversation_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    repos: RepositorySet = Depends(get_repos),
) -> ConversationDetailResponse:
    conv = await repos.conversations.get_conversation(current_user["id"], conversation_id)
    if conv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )
    msgs = await repos.conversations.list_messages(current_user["id"], conversation_id)
    return ConversationDetailResponse(
        **conv,
        messages=[ChatMessageResponse(**m) for m in msgs],
    )


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(
    conversation_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    repos: RepositorySet = Depends(get_repos),
) -> dict[str, Any]:
    deleted = await repos.conversations.delete_conversation(current_user["id"], conversation_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )
    return {"ok": True, "deleted": True, "id": conversation_id}


@router.post("/chat", response_model=ChatSendResponse)
async def send_chat(
    payload: ChatSendRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    chat_service: ChatService = Depends(get_chat_service),
) -> ChatSendResponse:
    """Send a chat message routed strictly to the selected AI provider."""
    try:
        result = await chat_service.send_message(
            user_id=current_user["id"],
            conversation_id=payload.conversation_id,
            provider=payload.provider,
            model=payload.model,
            message=payload.message,
            system_prompt=payload.system_prompt,
            retry_message_id=payload.retry_message_id,
        )
    except ChatServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return ChatSendResponse(
        conversation=ConversationResponse(**result["conversation"]),
        user_message=ChatMessageResponse(**result["user_message"]),
        assistant_message=ChatMessageResponse(**result["assistant_message"]),
        provider=result["provider"],
        model=result["model"],
        latency_ms=result["latency_ms"],
    )


@router.post("/chat/stream")
async def stream_chat(
    payload: ChatSendRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    chat_service: ChatService = Depends(get_chat_service),
) -> StreamingResponse:
    """Stream a chat response as SSE (`meta`, `delta`, `done`, `error`)."""
    generator = chat_service.stream_message(
        user_id=current_user["id"],
        conversation_id=payload.conversation_id,
        provider=payload.provider,
        model=payload.model,
        message=payload.message,
        system_prompt=payload.system_prompt,
        retry_message_id=payload.retry_message_id,
    )
    return StreamingResponse(
        generator,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
