"""Optional single-user authentication endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.config import Settings
from app.dependencies import (
    AUTH_PASSWORD_HASH_SETTING,
    get_app_settings,
    get_rate_limiter,
    get_repos,
    get_signing_key,
)
from app.repositories.base import RepositorySet
from app.schemas.auth import (
    AuthStatusResponse,
    LoginRequest,
    LoginResponse,
    LogoutResponse,
    PasswordUpdateRequest,
    PasswordUpdateResponse,
)
from app.security.auth import (
    SESSION_COOKIE_NAME,
    LoginRateLimiter,
    create_session_token,
    extract_token_from_request,
    hash_password,
    is_loopback_host,
    verify_password,
    verify_session_token,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _client_key(request: Request) -> str:
    return request.client.host if request.client and request.client.host else "unknown"


@router.get("/status", response_model=AuthStatusResponse)
async def auth_status(
    request: Request,
    repos: RepositorySet = Depends(get_repos),
    signing_key: bytes = Depends(get_signing_key),
) -> AuthStatusResponse:
    """Return whether password auth is enabled, current session status, and expose warning."""
    stored_hash = await repos.settings.get(AUTH_PASSWORD_HASH_SETTING)
    auth_enabled = bool(stored_hash and isinstance(stored_hash, str))
    expose_warning = (not auth_enabled) and (not is_loopback_host(request.headers.get("host")))

    if not auth_enabled:
        return AuthStatusResponse(
            auth_enabled=False,
            authenticated=True,
            expose_warning=expose_warning,
        )

    token = extract_token_from_request(
        request.cookies.get(SESSION_COOKIE_NAME),
        request.headers.get("authorization"),
    )
    authenticated = bool(token and verify_session_token(token, signing_key) is not None)
    return AuthStatusResponse(
        auth_enabled=True,
        authenticated=authenticated,
        expose_warning=False,
    )


@router.post("/login", response_model=LoginResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    repos: RepositorySet = Depends(get_repos),
    settings: Settings = Depends(get_app_settings),
    signing_key: bytes = Depends(get_signing_key),
    limiter: LoginRateLimiter = Depends(get_rate_limiter),
) -> LoginResponse:
    """Verify dashboard password, enforce rate limit, set HttpOnly cookie, and return Bearer token."""
    client_key = _client_key(request)
    if limiter.is_limited(client_key):
        retry_after = limiter.retry_after_seconds(client_key)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed login attempts. Try again in {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )

    stored_hash = await repos.settings.get(AUTH_PASSWORD_HASH_SETTING)
    if not stored_hash or not isinstance(stored_hash, str):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Dashboard password authentication is not enabled.",
        )

    if not verify_password(payload.password, stored_hash):
        limiter.record_failure(client_key)
        await repos.audit.log(
            actor="user",
            action="auth_login_failed",
            entity_type="auth",
            details={"client": client_key},
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid password.",
        )

    limiter.reset(client_key)
    token, exp = create_session_token(signing_key, ttl_hours=settings.session_ttl_hours)
    max_age = max(60, settings.session_ttl_hours * 3600)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=max_age,
        path="/",
    )
    await repos.audit.log(
        actor="user",
        action="auth_login_success",
        entity_type="auth",
        details={"client": client_key},
    )
    return LoginResponse(authenticated=True, access_token=token, expires_at=exp)


@router.post("/logout", response_model=LogoutResponse)
async def logout(response: Response) -> LogoutResponse:
    """Clear the session cookie."""
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/", samesite="lax", httponly=True)
    return LogoutResponse(authenticated=False, ok=True)


@router.put("/password", response_model=PasswordUpdateResponse)
async def update_password(
    payload: PasswordUpdateRequest,
    request: Request,
    response: Response,
    repos: RepositorySet = Depends(get_repos),
    settings: Settings = Depends(get_app_settings),
    signing_key: bytes = Depends(get_signing_key),
) -> PasswordUpdateResponse:
    """Enable, change, or disable the optional dashboard password."""
    stored_hash = await repos.settings.get(AUTH_PASSWORD_HASH_SETTING)
    currently_enabled = bool(stored_hash and isinstance(stored_hash, str))

    if currently_enabled and (
        not payload.current_password or not verify_password(payload.current_password, stored_hash)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Current password is required and must be valid.",
        )

    if payload.disable:
        await repos.settings.set(AUTH_PASSWORD_HASH_SETTING, "")
        response.delete_cookie(key=SESSION_COOKIE_NAME, path="/", samesite="lax", httponly=True)
        await repos.audit.log(actor="user", action="auth_password_disabled", entity_type="auth")
        return PasswordUpdateResponse(
            auth_enabled=False,
            message="Dashboard password authentication disabled.",
        )

    if not payload.new_password or len(payload.new_password) < 6:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="New password must be at least 6 characters long.",
        )

    new_hash = hash_password(payload.new_password)
    await repos.settings.set(AUTH_PASSWORD_HASH_SETTING, new_hash)
    token, _ = create_session_token(signing_key, ttl_hours=settings.session_ttl_hours)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=max(60, settings.session_ttl_hours * 3600),
        path="/",
    )
    await repos.audit.log(
        actor="user",
        action="auth_password_updated" if currently_enabled else "auth_password_enabled",
        entity_type="auth",
    )
    return PasswordUpdateResponse(
        auth_enabled=True,
        message="Dashboard password updated successfully.",
    )
