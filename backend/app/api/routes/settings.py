"""Settings, encrypted secrets vault, and emergency pause endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status

from app.dependencies import (
    AUTH_PASSWORD_HASH_SETTING,
    AUTH_TOKEN_VERSION_SETTING,
    get_alert_service,
    get_repos,
    get_vault,
    require_admin,
    require_auth,
)
from app.repositories.base import RepositorySet
from app.schemas.settings import (
    ALLOWED_SECRET_KEYS,
    DEFAULT_SETTINGS,
    PauseRequest,
    PauseResponse,
    SecretMeta,
    SecretsUpdateRequest,
    SecretsUpdateResponse,
    SettingsResponse,
    SettingsUpdateRequest,
)
from app.security.crypto import SecretVault
from app.services.alerts import AlertService

router = APIRouter(prefix="/settings", tags=["settings"], dependencies=[Depends(require_auth)])

_DISALLOWED_SETTING_KEYS = {
    AUTH_PASSWORD_HASH_SETTING,
    AUTH_TOKEN_VERSION_SETTING,
}


def _build_secret_summary(
    raw_meta: dict[str, dict[str, Any]],
) -> tuple[dict[str, SecretMeta], bool, bool, bool, bool]:
    metadata: dict[str, SecretMeta] = {}
    for key in ALLOWED_SECRET_KEYS:
        entry = raw_meta.get(key)
        if entry:
            metadata[key] = SecretMeta(
                is_set=True,
                hint=str(entry.get("hint", "")),
                updated_at=entry.get("updated_at"),
            )
        else:
            metadata[key] = SecretMeta(is_set=False, hint="", updated_at=None)

    has_api_key = any(
        metadata[k].is_set
        for k in ("gemini_api_key", "groq_api_key", "openrouter_api_key", "custom_openai_api_key")
    )
    has_app_password = metadata["gmail_app_password"].is_set
    has_bot_token = metadata["telegram_bot_token"].is_set
    has_sidecar_token = metadata["wa_sidecar_token"].is_set
    return metadata, has_api_key, has_app_password, has_bot_token, has_sidecar_token


@router.get("", response_model=SettingsResponse)
async def get_settings_endpoint(repos: RepositorySet = Depends(get_repos)) -> SettingsResponse:
    """Return merged non-secret settings and masked secret presence flags (never plaintext)."""
    stored = await repos.settings.get_all()
    merged = dict(DEFAULT_SETTINGS)
    for key, value in stored.items():
        if key in _DISALLOWED_SETTING_KEYS:
            continue
        merged[key] = value

    raw_meta = await repos.settings.list_secret_metadata()
    secrets_meta, has_api_key, has_app_password, has_bot_token, has_sidecar_token = (
        _build_secret_summary(raw_meta)
    )
    return SettingsResponse(
        settings=merged,
        secrets=secrets_meta,
        has_api_key=has_api_key,
        has_app_password=has_app_password,
        has_bot_token=has_bot_token,
        has_sidecar_token=has_sidecar_token,
    )


@router.put("", response_model=SettingsResponse, dependencies=[Depends(require_admin)])
async def update_settings_endpoint(
    payload: SettingsUpdateRequest,
    repos: RepositorySet = Depends(get_repos),
    alerts: AlertService = Depends(get_alert_service),
) -> SettingsResponse:
    """Update non-secret runtime settings."""
    forbidden = sorted(k for k in payload.settings if k in _DISALLOWED_SETTING_KEYS)
    if forbidden:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Protected internal setting(s) cannot be modified: {', '.join(forbidden)}",
        )
    sanitized = {k: v for k, v in payload.settings.items() if k not in _DISALLOWED_SETTING_KEYS}
    await repos.settings.set_many(sanitized)
    await repos.audit.log(
        actor="user",
        action="settings_updated",
        entity_type="settings",
        details={"keys": sorted(sanitized.keys())},
    )
    await alerts.emit_event("settings_updated", {"keys": sorted(sanitized.keys())})
    return await get_settings_endpoint(repos)


@router.put("/secrets", response_model=SecretsUpdateResponse, dependencies=[Depends(require_admin)])
async def update_secrets_endpoint(
    payload: SecretsUpdateRequest,
    repos: RepositorySet = Depends(get_repos),
    vault: SecretVault = Depends(get_vault),
) -> SecretsUpdateResponse:
    """Encrypt and store credentials in SQLite. Never returns plaintext secrets."""
    invalid_keys = [k for k in payload.secrets if k not in ALLOWED_SECRET_KEYS]
    if invalid_keys:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unsupported secret key(s): {', '.join(invalid_keys)}",
        )

    updated_keys: list[str] = []
    deleted_keys: list[str] = []

    for key, raw_value in payload.secrets.items():
        if raw_value is None or raw_value.strip() == "":
            removed = await repos.settings.delete_secret(key)
            if removed:
                deleted_keys.append(key)
            continue
        cleaned = raw_value.strip()
        ciphertext = vault.encrypt(cleaned)
        hint = vault.mask(cleaned)
        await repos.settings.set_secret_ciphertext(key, ciphertext, hint)
        updated_keys.append(key)

    await repos.audit.log(
        actor="user",
        action="secrets_updated",
        entity_type="secrets",
        details={"updated_keys": updated_keys, "deleted_keys": deleted_keys},
    )

    raw_meta = await repos.settings.list_secret_metadata()
    secrets_meta, has_api_key, has_app_password, has_bot_token, has_sidecar_token = (
        _build_secret_summary(raw_meta)
    )
    return SecretsUpdateResponse(
        updated_keys=updated_keys,
        deleted_keys=deleted_keys,
        secrets=secrets_meta,
        has_api_key=has_api_key,
        has_app_password=has_app_password,
        has_bot_token=has_bot_token,
        has_sidecar_token=has_sidecar_token,
    )


@router.post("/pause", response_model=PauseResponse, dependencies=[Depends(require_admin)])
async def pause_outreach(
    payload: PauseRequest,
    repos: RepositorySet = Depends(get_repos),
    alerts: AlertService = Depends(get_alert_service),
) -> PauseResponse:
    """Emergency pause or resume all outbound outreach & follow-up workers."""
    await repos.settings.set("outreach_paused", payload.paused)
    await repos.audit.log(
        actor="user",
        action="outreach_paused" if payload.paused else "outreach_resumed",
        entity_type="settings",
        details={"reason": payload.reason or ""},
    )
    await alerts.notify(
        "Outreach Paused" if payload.paused else "Outreach Resumed",
        payload.reason
        or (
            "All automated outreach and follow-ups are paused."
            if payload.paused
            else "Automated outreach and follow-ups have resumed."
        ),
        severity="warning" if payload.paused else "info",
        metadata={"outreach_paused": payload.paused},
    )
    return PauseResponse(outreach_paused=payload.paused, reason=payload.reason)


@router.post("/alerts/test", response_model=dict[str, Any], dependencies=[Depends(require_admin)])
async def test_alerts_endpoint(
    channel: str = "all",
    alerts: AlertService = Depends(get_alert_service),
) -> dict[str, Any]:
    """Send a test alert to SSE, Telegram, and/or Email."""
    results = await alerts.test_alert(channel=channel)
    return {"ok": True, "channel": channel, "results": results}

