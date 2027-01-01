"""Official OpenAI 'Sign in with ChatGPT' (SIWC) OAuth API routes."""

from __future__ import annotations

import html
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from app.dependencies import (
    _resolve_user_from_token,
    get_current_user,
    get_openai_oauth_service,
    get_repos,
    get_signing_key,
)
from app.security.auth import SESSION_COOKIE_NAME, extract_token_from_request
from app.services.openai_oauth import OpenAIOAuthError, OpenAIOAuthService

router = APIRouter(prefix="/oauth/chatgpt", tags=["oauth-chatgpt"])


class OAuthStartRequest(BaseModel):
    redirect_uri: str | None = None


@router.get("/status")
async def get_chatgpt_oauth_status(
    current_user: dict[str, Any] = Depends(get_current_user),
    oauth_service: OpenAIOAuthService = Depends(get_openai_oauth_service),
) -> dict[str, Any]:
    """Return current user's ChatGPT SIWC connection state (never exposes tokens or secrets)."""
    return await oauth_service.get_status(current_user["id"])


@router.post("/start")
async def start_chatgpt_oauth(
    payload: OAuthStartRequest | None = None,
    current_user: dict[str, Any] = Depends(get_current_user),
    oauth_service: OpenAIOAuthService = Depends(get_openai_oauth_service),
) -> dict[str, Any]:
    """Start official OpenAI SIWC OAuth 2.0 + PKCE (S256) authorization flow."""
    redirect_override = payload.redirect_uri if payload else None
    try:
        return await oauth_service.start_authorization(
            current_user["id"],
            redirect_uri_override=redirect_override,
        )
    except OpenAIOAuthError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc


def _callback_html(title: str, message: str, ok: bool) -> HTMLResponse:
    accent = "#16a34a" if ok else "#dc2626"
    safe_title = html.escape(title)
    safe_msg = html.escape(message)
    body = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>{safe_title}</title>
  <style>
    body {{ font-family: system-ui, -apple-system, sans-serif; display:flex; align-items:center; justify-content:center; min-height:100vh; margin:0; background:#0f172a; color:#f8fafc; }}
    .card {{ max-width:460px; padding:2rem; border-radius:16px; background:#1e293b; border:1px solid #334155; text-align:center; }}
    .badge {{ display:inline-block; padding:0.35rem 0.75rem; border-radius:999px; font-size:0.85rem; font-weight:600; background:{accent}22; color:{accent}; margin-bottom:1rem; }}
    h1 {{ font-size:1.35rem; margin:0 0 0.75rem; }}
    p {{ color:#cbd5e1; line-height:1.5; margin:0 0 1.25rem; }}
    a {{ display:inline-block; padding:0.65rem 1.2rem; border-radius:10px; background:#3b82f6; color:#fff; text-decoration:none; font-weight:600; }}
  </style>
</head>
<body>
  <div class="card">
    <div class="badge">{"Success" if ok else "Action Needed"}</div>
    <h1>{safe_title}</h1>
    <p>{safe_msg}</p>
    <a href="/#/settings">Return to ZCAE</a>
  </div>
</body>
</html>"""
    return HTMLResponse(content=body, status_code=200 if ok else 400)


async def process_oauth_callback(
    *,
    request: Request,
    oauth_service: OpenAIOAuthService,
    code: str | None = None,
    state: str | None = None,
    client_id: str | None = None,
    error: str | None = None,
    error_description: str | None = None,
    response_format: str | None = None,
) -> dict[str, Any] | HTMLResponse:
    wants_html = response_format == "html" or (
        response_format != "json"
        and "text/html" in (request.headers.get("accept") or "").lower()
    )

    expected_user_id: str | None = None
    cookie_token = request.cookies.get(SESSION_COOKIE_NAME)
    auth_header = request.headers.get("authorization")
    token = extract_token_from_request(cookie_token, auth_header)
    if token:
        repos = get_repos(request)
        signing_key = get_signing_key(request)
        resolved = await _resolve_user_from_token(token, repos, signing_key)
        if resolved is not None:
            expected_user_id = str(resolved["id"])
        elif auth_header:
            if wants_html:
                return _callback_html(
                    "ChatGPT Connection Failed",
                    "Invalid authentication token.",
                    ok=False,
                )
            raise HTTPException(
                status_code=401,
                detail="Authentication required.",
                headers={"WWW-Authenticate": "Bearer"},
            )

    try:
        result = await oauth_service.handle_callback(
            code=code,
            state=state,
            error=error,
            error_description=error_description,
            expected_user_id=expected_user_id,
            callback_client_id=client_id,
        )
    except OpenAIOAuthError as exc:
        if wants_html:
            return _callback_html("ChatGPT Connection Failed", str(exc), ok=False)
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc

    if wants_html:
        ok = result.get("state") == "connected" and bool(result.get("has_plan_usage_scope"))
        msg = (
            "Your ChatGPT account is connected. You can close this tab and return to ZCAE."
            if ok
            else str(result.get("last_error") or f"Connection state: {result.get('state')}")
        )
        return _callback_html(
            "ChatGPT Connected" if ok else "Authorization Incomplete",
            msg,
            ok=ok,
        )
    return result


@router.get("/callback")
async def chatgpt_oauth_callback(
    request: Request,
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    client_id: str | None = Query(default=None),
    error: str | None = Query(default=None),
    error_description: str | None = Query(default=None),
    format: str | None = Query(default=None),
    oauth_service: OpenAIOAuthService = Depends(get_openai_oauth_service),
) -> Any:
    """Handle official OpenAI SIWC OAuth callback, validate PKCE/state, and exchange code."""
    return await process_oauth_callback(
        request=request,
        oauth_service=oauth_service,
        code=code,
        state=state,
        client_id=client_id,
        error=error,
        error_description=error_description,
        response_format=format,
    )


@router.post("/refresh")
async def refresh_chatgpt_oauth(
    force: bool = Query(default=False),
    current_user: dict[str, Any] = Depends(get_current_user),
    oauth_service: OpenAIOAuthService = Depends(get_openai_oauth_service),
) -> dict[str, Any]:
    """Perform an async-locked rotating refresh token exchange for the current user."""
    try:
        return await oauth_service.refresh_tokens(current_user["id"], force=force)
    except OpenAIOAuthError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc


@router.post("/verify")
async def verify_chatgpt_oauth(
    current_user: dict[str, Any] = Depends(get_current_user),
    oauth_service: OpenAIOAuthService = Depends(get_openai_oauth_service),
) -> dict[str, Any]:
    """Verify current user's ChatGPT OAuth access token against `GET /v1/models`."""
    ok, models, status_data = await oauth_service.verify_connection(current_user["id"])
    return {
        "ok": ok,
        "models": models,
        "status": status_data,
    }


@router.post("/disconnect")
async def disconnect_chatgpt_oauth(
    current_user: dict[str, Any] = Depends(get_current_user),
    oauth_service: OpenAIOAuthService = Depends(get_openai_oauth_service),
) -> dict[str, Any]:
    """Revoke refresh token at OpenAI (best-effort) and wipe encrypted tokens from vault."""
    return await oauth_service.disconnect(current_user["id"])
