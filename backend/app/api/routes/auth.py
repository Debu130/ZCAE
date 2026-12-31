"""Authentication endpoints supporting both single-user admin mode and multi-user accounts."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.config import Settings
from app.dependencies import (
    AUTH_PASSWORD_HASH_SETTING,
    AUTH_TOKEN_VERSION_SETTING,
    DEFAULT_ADMIN_ID,
    _resolve_user_from_token,
    get_app_settings,
    get_auth_token_version,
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
    RegisterRequest,
    UserPublic,
)
from app.security.auth import (
    SESSION_COOKIE_NAME,
    LoginRateLimiter,
    create_session_token,
    extract_token_from_request,
    hash_password,
    is_loopback_host,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _client_key(request: Request) -> str:
    return request.client.host if request.client and request.client.host else "unknown"


def _to_public_user(user: dict | None) -> UserPublic | None:
    if not user:
        return None
    return UserPublic(
        id=str(user["id"]),
        username=str(user["username"]),
        email=user.get("email"),
        role=str(user.get("role") or "user"),
        preferred_ai_provider=user.get("preferred_ai_provider"),
    )


def _set_session_cookie(response: Response, token: str, settings: Settings) -> None:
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


@router.get("/status", response_model=AuthStatusResponse)
async def auth_status(
    request: Request,
    repos: RepositorySet = Depends(get_repos),
    settings: Settings = Depends(get_app_settings),
    signing_key: bytes = Depends(get_signing_key),
) -> AuthStatusResponse:
    """Return whether password auth is enabled, current session status, user info, and warning."""
    stored_hash = await repos.settings.get(AUTH_PASSWORD_HASH_SETTING)
    auth_enabled = bool(stored_hash and isinstance(stored_hash, str))
    expose_warning = (not auth_enabled) and (not is_loopback_host(request.headers.get("host")))

    token = extract_token_from_request(
        request.cookies.get(SESSION_COOKIE_NAME),
        request.headers.get("authorization"),
    )
    resolved_user = (
        await _resolve_user_from_token(token, repos, signing_key) if token else None
    )

    if not auth_enabled:
        if resolved_user is None:
            resolved_user = await repos.users.get(DEFAULT_ADMIN_ID)
        return AuthStatusResponse(
            auth_enabled=False,
            authenticated=True,
            expose_warning=expose_warning,
            allow_registration=settings.zcae_allow_registration,
            user=_to_public_user(resolved_user),
        )

    return AuthStatusResponse(
        auth_enabled=True,
        authenticated=resolved_user is not None,
        expose_warning=False,
        allow_registration=settings.zcae_allow_registration,
        user=_to_public_user(resolved_user),
    )


@router.post("/register", response_model=LoginResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    repos: RepositorySet = Depends(get_repos),
    settings: Settings = Depends(get_app_settings),
    signing_key: bytes = Depends(get_signing_key),
    limiter: LoginRateLimiter = Depends(get_rate_limiter),
) -> LoginResponse:
    """Register a new standard local user account and start an authenticated session."""
    if not settings.zcae_allow_registration:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="New user registration is disabled on this server.",
        )

    client_key = f"reg:{_client_key(request)}"
    if limiter.is_limited(client_key):
        retry_after = limiter.retry_after_seconds(client_key)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many registration attempts. Try again in {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )

    username = payload.username.strip()
    email = payload.email.strip().lower() if payload.email and payload.email.strip() else None

    if email and "@" not in email:
        limiter.record_failure(client_key)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Please provide a valid email address.",
        )

    if await repos.users.get_by_username(username) is not None:
        limiter.record_failure(client_key)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="That username is already taken.",
        )

    if email and await repos.users.get_by_email(email) is not None:
        limiter.record_failure(client_key)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="That email address is already registered.",
        )

    password_hash = hash_password(payload.password)
    user = await repos.users.create(
        {
            "username": username,
            "email": email,
            "password_hash": password_hash,
            "role": "user",
            "is_active": True,
            "token_version": 0,
        }
    )

    # Track successful registrations in the same per-client window so automated
    # scripts cannot create unlimited accounts by avoiding errors.
    limiter.record_failure(client_key)
    token, exp = create_session_token(
        signing_key,
        ttl_hours=settings.session_ttl_hours,
        subject=user["username"],
        token_version=int(user["token_version"]),
        user_id=user["id"],
    )
    _set_session_cookie(response, token, settings)
    await repos.audit.log(
        actor=user["id"],
        action="auth_user_registered",
        entity_type="user",
        entity_id=user["id"],
        details={"username": user["username"]},
    )
    return LoginResponse(
        authenticated=True,
        access_token=token,
        expires_at=exp,
        user=_to_public_user(user),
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
    """Verify credentials for either single-user admin password or registered username/email."""
    client_key = _client_key(request)
    if limiter.is_limited(client_key):
        retry_after = limiter.retry_after_seconds(client_key)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed login attempts. Try again in {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )

    identifier = (payload.username or payload.email or "").strip()

    # Multi-user account login (username or email provided, and not purely legacy admin password flow).
    if identifier:
        user = await repos.users.get_by_login(identifier)
        stored_hash: str | None = None
        if user is not None:
            if user["id"] == DEFAULT_ADMIN_ID:
                admin_setting_hash = await repos.settings.get(AUTH_PASSWORD_HASH_SETTING)
                stored_hash = (
                    admin_setting_hash
                    if isinstance(admin_setting_hash, str) and admin_setting_hash
                    else user.get("password_hash")
                )
            else:
                stored_hash = user.get("password_hash")

        if (
            user is None
            or not user["is_active"]
            or not stored_hash
            or not verify_password(payload.password, stored_hash)
        ):
            limiter.record_failure(client_key)
            await repos.audit.log(
                actor="user",
                action="auth_login_failed",
                entity_type="auth",
                details={"client": client_key, "identifier": identifier[:64]},
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials.",
            )

        limiter.reset(client_key)
        if user["id"] == DEFAULT_ADMIN_ID:
            token_version = await get_auth_token_version(repos)
        else:
            token_version = int(user["token_version"])

        token, exp = create_session_token(
            signing_key,
            ttl_hours=settings.session_ttl_hours,
            subject=user["username"],
            token_version=token_version,
            user_id=user["id"],
        )
        _set_session_cookie(response, token, settings)
        await repos.audit.log(
            actor=user["id"],
            action="auth_login_success",
            entity_type="auth",
            details={"client": client_key},
        )
        return LoginResponse(
            authenticated=True,
            access_token=token,
            expires_at=exp,
            user=_to_public_user(user),
        )

    # Legacy single-user password login (no username/email).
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
    token_version = await get_auth_token_version(repos)
    admin_user = await repos.users.get(DEFAULT_ADMIN_ID)
    token, exp = create_session_token(
        signing_key,
        ttl_hours=settings.session_ttl_hours,
        subject="admin",
        token_version=token_version,
        user_id=DEFAULT_ADMIN_ID,
    )
    _set_session_cookie(response, token, settings)
    await repos.audit.log(
        actor=DEFAULT_ADMIN_ID,
        action="auth_login_success",
        entity_type="auth",
        details={"client": client_key},
    )
    return LoginResponse(
        authenticated=True,
        access_token=token,
        expires_at=exp,
        user=_to_public_user(admin_user),
    )


@router.post("/logout", response_model=LogoutResponse)
async def logout(
    request: Request,
    response: Response,
    all_sessions: bool = False,
    repos: RepositorySet = Depends(get_repos),
    signing_key: bytes = Depends(get_signing_key),
) -> LogoutResponse:
    """Clear the session cookie; optionally revoke all issued tokens when all_sessions=true."""
    if all_sessions:
        stored_hash = await repos.settings.get(AUTH_PASSWORD_HASH_SETTING)
        auth_enabled = bool(stored_hash and isinstance(stored_hash, str))
        token = extract_token_from_request(
            request.cookies.get(SESSION_COOKIE_NAME),
            request.headers.get("authorization"),
        )
        resolved_user = (
            await _resolve_user_from_token(token, repos, signing_key) if token else None
        )
        if resolved_user and resolved_user["id"] != DEFAULT_ADMIN_ID:
            await repos.users.increment_token_version(resolved_user["id"])
        elif (resolved_user and resolved_user["id"] == DEFAULT_ADMIN_ID) or not auth_enabled:
            current_ver = await get_auth_token_version(repos)
            new_ver = current_ver + 1
            await repos.settings.set(AUTH_TOKEN_VERSION_SETTING, new_ver)
            await repos.users.update(DEFAULT_ADMIN_ID, {"token_version": new_ver})
        # When auth_enabled is True and no valid session token is presented,
        # do NOT touch token_version (prevents unauthenticated admin logout DoS).
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/", samesite="lax", httponly=True)
    return LogoutResponse(authenticated=False, ok=True)


@router.post("/logout-all", response_model=LogoutResponse)
async def logout_all(
    request: Request,
    response: Response,
    repos: RepositorySet = Depends(get_repos),
    signing_key: bytes = Depends(get_signing_key),
) -> LogoutResponse:
    """Revoke all previously issued session/Bearer tokens for the current user and clear cookie."""
    stored_hash = await repos.settings.get(AUTH_PASSWORD_HASH_SETTING)
    auth_enabled = bool(stored_hash and isinstance(stored_hash, str))
    token = extract_token_from_request(
        request.cookies.get(SESSION_COOKIE_NAME),
        request.headers.get("authorization"),
    )
    resolved_user = (
        await _resolve_user_from_token(token, repos, signing_key) if token else None
    )
    if auth_enabled and resolved_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required to revoke all sessions.",
        )
    if resolved_user and resolved_user["id"] != DEFAULT_ADMIN_ID:
        await repos.users.increment_token_version(resolved_user["id"])
        actor = resolved_user["id"]
    else:
        current_ver = await get_auth_token_version(repos)
        new_ver = current_ver + 1
        await repos.settings.set(AUTH_TOKEN_VERSION_SETTING, new_ver)
        await repos.users.update(DEFAULT_ADMIN_ID, {"token_version": new_ver})
        actor = DEFAULT_ADMIN_ID
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/", samesite="lax", httponly=True)
    await repos.audit.log(actor=actor, action="auth_logout_all", entity_type="auth")
    return LogoutResponse(authenticated=False, ok=True)


@router.put("/password", response_model=PasswordUpdateResponse)
async def update_password(
    payload: PasswordUpdateRequest,
    request: Request,
    response: Response,
    repos: RepositorySet = Depends(get_repos),
    settings: Settings = Depends(get_app_settings),
    signing_key: bytes = Depends(get_signing_key),
    limiter: LoginRateLimiter = Depends(get_rate_limiter),
) -> PasswordUpdateResponse:
    """Enable, change, or disable the optional dashboard password."""
    client_key = _client_key(request)
    if limiter.is_limited(client_key):
        retry_after = limiter.retry_after_seconds(client_key)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed attempts. Try again in {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )

    stored_hash = await repos.settings.get(AUTH_PASSWORD_HASH_SETTING)
    currently_enabled = bool(stored_hash and isinstance(stored_hash, str))

    if currently_enabled and (
        not payload.current_password or not verify_password(payload.current_password, stored_hash)
    ):
        limiter.record_failure(client_key)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Current password is required and must be valid.",
        )

    if currently_enabled:
        limiter.reset(client_key)

    new_version = (await get_auth_token_version(repos)) + 1

    if payload.disable:
        await repos.settings.set(AUTH_PASSWORD_HASH_SETTING, "")
        await repos.settings.set(AUTH_TOKEN_VERSION_SETTING, new_version)
        await repos.users.update(
            DEFAULT_ADMIN_ID,
            {"password_hash": None, "token_version": new_version},
        )
        response.delete_cookie(key=SESSION_COOKIE_NAME, path="/", samesite="lax", httponly=True)
        await repos.audit.log(actor=DEFAULT_ADMIN_ID, action="auth_password_disabled", entity_type="auth")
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
    await repos.settings.set(AUTH_TOKEN_VERSION_SETTING, new_version)
    await repos.users.update(
        DEFAULT_ADMIN_ID,
        {"password_hash": new_hash, "token_version": new_version},
    )
    token, _ = create_session_token(
        signing_key,
        ttl_hours=settings.session_ttl_hours,
        subject="admin",
        token_version=new_version,
        user_id=DEFAULT_ADMIN_ID,
    )
    _set_session_cookie(response, token, settings)
    await repos.audit.log(
        actor=DEFAULT_ADMIN_ID,
        action="auth_password_updated" if currently_enabled else "auth_password_enabled",
        entity_type="auth",
    )
    return PasswordUpdateResponse(
        auth_enabled=True,
        message="Dashboard password updated successfully.",
    )
