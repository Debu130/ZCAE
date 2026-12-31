"""Communication channel status, Gmail SMTP/IMAP/OAuth, and Baileys sidecar routes."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.config import Settings
from app.dependencies import (
    get_app_settings,
    get_gmail_poller,
    get_repos,
    get_vault,
    require_auth,
)
from app.repositories.base import RepositorySet
from app.schemas.channels import (
    BaileysSendTestRequest,
    ChannelInfo,
    ChannelsStatusResponse,
)
from app.schemas.settings import DEFAULT_SETTINGS
from app.security.crypto import SecretVault
from app.services.autonomy import evaluate_rate_warning
from app.services.channels.base import OutboundMessage
from app.services.channels.dispatcher import (
    build_baileys_client,
    build_gmail_oauth_client,
    build_gmail_smtp_adapter,
    decrypt_secret,
)
from app.services.channels.gmail_oauth import build_oauth_consent_url
from app.services.channels.stubs import PSTN_VOICE_DEFERRED_NOTE
from app.workers.gmail_poller import GmailPollerWorker

router = APIRouter(prefix="/channels", tags=["channels"], dependencies=[Depends(require_auth)])

_OAUTH_STATE_KEY = "gmail_oauth_csrf_state"


@router.get("/status", response_model=ChannelsStatusResponse)
async def channels_status(
    repos: RepositorySet = Depends(get_repos),
    vault: SecretVault = Depends(get_vault),
    settings: Settings = Depends(get_app_settings),
) -> ChannelsStatusResponse:
    gmail_addr = await decrypt_secret(repos, vault, "gmail_address")
    gmail_pw = await decrypt_secret(repos, vault, "gmail_app_password")
    oauth_client = await build_gmail_oauth_client(repos, vault, settings)
    baileys = await build_baileys_client(repos, vault, settings)
    baileys_status = await baileys.get_status(include_qr=False)

    today_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    gmail_today = await repos.analytics.count_events_since(
        event_type="send",
        since_iso=today_start,
        channel="gmail",
    )
    warn_threshold = int(
        await repos.settings.get(
            "gmail_daily_warn_threshold",
            DEFAULT_SETTINGS["gmail_daily_warn_threshold"],
        )
    )
    daily_limit = int(
        await repos.settings.get("daily_send_limit", DEFAULT_SETTINGS["daily_send_limit"])
    )
    rate_warn = evaluate_rate_warning(
        channel="gmail",
        sent_today=gmail_today,
        safe_threshold=warn_threshold,
        daily_cap=daily_limit,
    )

    gmail_configured = bool((gmail_addr and gmail_pw) or oauth_client.is_configured)
    gmail_mode = "oauth2" if oauth_client.is_configured else "smtp_imap"

    channels = [
        ChannelInfo(
            name="gmail",
            enabled=True,
            configured=gmail_configured,
            status="ready" if gmail_configured else "not_configured",
            mode=gmail_mode,
            note="Supports App Password SMTP/IMAP and optional Gmail API OAuth 2.0.",
        ),
        ChannelInfo(
            name="whatsapp_click",
            enabled=True,
            configured=True,
            status="ready",
            mode="click_to_chat",
            note="Zero-ban-risk wa.me click-to-chat draft builder.",
        ),
        ChannelInfo(
            name="linkedin_dm",
            enabled=True,
            configured=True,
            status="ready",
            mode="copy_ready_draft",
            note="Copy-ready LinkedIn DM drafts (no automated scraping).",
        ),
        ChannelInfo(
            name="instagram_dm",
            enabled=True,
            configured=True,
            status="ready",
            mode="copy_ready_draft",
            note="Copy-ready Instagram DM drafts (no automated scraping).",
        ),
        ChannelInfo(
            name="whatsapp_baileys",
            enabled=bool(baileys_status.get("enabled")),
            configured=bool(baileys_status.get("enabled")),
            status=str(baileys_status.get("state") or "disabled"),
            mode="opt_in_sidecar",
            note=str(baileys_status.get("disclaimer") or ""),
            metadata={"reachable": bool(baileys_status.get("reachable"))},
        ),
        ChannelInfo(
            name="telegram_stub",
            enabled=False,
            configured=False,
            status="phase_2_stub",
            mode="stub",
            note="Phase-2 stub. Telegram is active for internal owner alerts only.",
        ),
        ChannelInfo(
            name="sms_stub",
            enabled=False,
            configured=False,
            status="phase_2_stub",
            mode="stub",
            note="Phase-2 stub for Android SMS gateway integration.",
        ),
    ]

    return ChannelsStatusResponse(
        channels=channels,
        gmail_sends_today=gmail_today,
        gmail_daily_warn_threshold=warn_threshold,
        rate_warning=rate_warn.message or None,
        pstn_voice_note=PSTN_VOICE_DEFERRED_NOTE,
    )


@router.post("/gmail/test", response_model=dict[str, Any])
async def test_gmail_connection(
    repos: RepositorySet = Depends(get_repos),
    vault: SecretVault = Depends(get_vault),
) -> dict[str, Any]:
    adapter = await build_gmail_smtp_adapter(repos, vault)
    return await adapter.test_connection()


@router.post("/gmail/poll-now", response_model=dict[str, Any])
async def poll_gmail_now(
    gmail_poller: GmailPollerWorker = Depends(get_gmail_poller),
) -> dict[str, Any]:
    return await gmail_poller.poll_once(force=True)


@router.get("/gmail/oauth/start", response_model=dict[str, Any])
async def gmail_oauth_start(
    repos: RepositorySet = Depends(get_repos),
    vault: SecretVault = Depends(get_vault),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    client_id = await decrypt_secret(repos, vault, "gmail_oauth_client_id")
    if not client_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="gmail_oauth_client_id is not configured in Secrets.",
        )
    state = secrets.token_urlsafe(24)
    await repos.settings.set(_OAUTH_STATE_KEY, state)
    url = build_oauth_consent_url(
        client_id=client_id,
        redirect_uri=settings.gmail_oauth_redirect_uri,
        state=state,
    )
    return {"auth_url": url, "state": state, "redirect_uri": settings.gmail_oauth_redirect_uri}


@router.get("/gmail/oauth/callback", response_model=dict[str, Any])
async def gmail_oauth_callback(
    code: str = Query(min_length=1),
    state: str = Query(default=""),
    repos: RepositorySet = Depends(get_repos),
    vault: SecretVault = Depends(get_vault),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    expected_state = str(await repos.settings.get(_OAUTH_STATE_KEY, "") or "")
    if not expected_state or not state or not secrets.compare_digest(state, expected_state):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid OAuth CSRF state parameter.",
        )
    oauth_client = await build_gmail_oauth_client(repos, vault, settings)
    if not (oauth_client.client_id and oauth_client.client_secret):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Gmail OAuth client ID/secret not configured.",
        )
    try:
        tokens = await oauth_client.exchange_code(code)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"OAuth token exchange failed: {exc}",
        ) from exc

    if tokens.get("access_token"):
        access_tok = str(tokens["access_token"])
        await repos.settings.set_secret_ciphertext(
            "gmail_oauth_access_token", vault.encrypt(access_tok), vault.mask(access_tok)
        )
    if tokens.get("refresh_token"):
        refresh_tok = str(tokens["refresh_token"])
        await repos.settings.set_secret_ciphertext(
            "gmail_oauth_refresh_token", vault.encrypt(refresh_tok), vault.mask(refresh_tok)
        )
    await repos.settings.set(_OAUTH_STATE_KEY, "")
    return {"ok": True, "connected": True, "has_refresh_token": bool(tokens.get("refresh_token"))}


@router.get("/baileys/status", response_model=dict[str, Any])
async def baileys_status(
    repos: RepositorySet = Depends(get_repos),
    vault: SecretVault = Depends(get_vault),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    client = await build_baileys_client(repos, vault, settings)
    return await client.get_status(include_qr=True)


@router.post("/baileys/connect", response_model=dict[str, Any])
async def baileys_connect(
    repos: RepositorySet = Depends(get_repos),
    vault: SecretVault = Depends(get_vault),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    client = await build_baileys_client(repos, vault, settings)
    return await client.connect()


@router.post("/baileys/disconnect", response_model=dict[str, Any])
async def baileys_disconnect(
    repos: RepositorySet = Depends(get_repos),
    vault: SecretVault = Depends(get_vault),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    client = await build_baileys_client(repos, vault, settings)
    return await client.disconnect()


@router.post("/baileys/send-test", response_model=dict[str, Any])
async def baileys_send_test(
    payload: BaileysSendTestRequest,
    repos: RepositorySet = Depends(get_repos),
    vault: SecretVault = Depends(get_vault),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    client = await build_baileys_client(repos, vault, settings)
    result = await client.send(
        OutboundMessage(to=payload.to, body=payload.text, dry_run=payload.dry_run)
    )
    return {
        "ok": result.ok,
        "status": result.status,
        "external_message_id": result.external_message_id,
        "error": result.error,
        "metadata": result.metadata,
    }
