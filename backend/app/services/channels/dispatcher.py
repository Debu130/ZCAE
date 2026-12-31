"""Shared channel adapter builder and secret decryption helper."""

from __future__ import annotations

from typing import Any

from app.config import Settings
from app.repositories.base import RepositorySet
from app.security.crypto import SecretVault
from app.services.channels.baileys_client import BaileysSidecarClient
from app.services.channels.base import OutboundMessage, SendResult
from app.services.channels.gmail_oauth import GmailOAuthClient
from app.services.channels.gmail_smtp_imap import GmailSmtpImapAdapter
from app.services.channels.social_dm import SocialDMAdapter
from app.services.channels.stubs import AndroidSmsStubAdapter, TelegramStubAdapter
from app.services.channels.whatsapp_click import WhatsAppClickAdapter


async def decrypt_secret(repos: RepositorySet, vault: SecretVault, key: str) -> str:
    """Safely decrypt a secret from SQLite Vault; returns empty string if missing/invalid."""
    stored = await repos.settings.get_secret_ciphertext(key)
    if not stored:
        return ""
    ciphertext, _ = stored
    try:
        return vault.decrypt(ciphertext).strip()
    except Exception:
        return ""


async def build_gmail_smtp_adapter(
    repos: RepositorySet,
    vault: SecretVault,
) -> GmailSmtpImapAdapter:
    email_addr = await decrypt_secret(repos, vault, "gmail_address")
    app_pw = await decrypt_secret(repos, vault, "gmail_app_password")
    sender_name = str(await repos.settings.get("sender_name", "AI Executive") or "AI Executive")
    return GmailSmtpImapAdapter(
        email_address=email_addr,
        app_password=app_pw,
        sender_name=sender_name,
    )


async def build_gmail_oauth_client(
    repos: RepositorySet,
    vault: SecretVault,
    settings: Settings,
) -> GmailOAuthClient:
    return GmailOAuthClient(
        client_id=await decrypt_secret(repos, vault, "gmail_oauth_client_id"),
        client_secret=await decrypt_secret(repos, vault, "gmail_oauth_client_secret"),
        redirect_uri=settings.gmail_oauth_redirect_uri,
        access_token=await decrypt_secret(repos, vault, "gmail_oauth_access_token"),
        refresh_token=await decrypt_secret(repos, vault, "gmail_oauth_refresh_token"),
        sender_email=await decrypt_secret(repos, vault, "gmail_address"),
    )


async def build_baileys_client(
    repos: RepositorySet,
    vault: SecretVault,
    settings: Settings,
) -> BaileysSidecarClient:
    setting_enabled = await repos.settings.get("baileys_enabled", None)
    enabled = bool(settings.wa_sidecar_enabled if setting_enabled is None else setting_enabled)
    token = await decrypt_secret(repos, vault, "wa_sidecar_token") or settings.wa_sidecar_token
    return BaileysSidecarClient(
        base_url=settings.wa_sidecar_url,
        token=token,
        enabled=enabled,
    )


async def dispatch_outbound_message(
    *,
    repos: RepositorySet,
    vault: SecretVault,
    settings: Settings,
    channel: str,
    lead: dict[str, Any],
    body: str,
    subject: str | None = None,
    message_id: str | None = None,
    thread_id: str | None = None,
    in_reply_to: str | None = None,
    dry_run: bool = False,
) -> SendResult:
    """Resolve the right channel adapter and send/build the outbound message."""
    if channel == "gmail":
        oauth_client = await build_gmail_oauth_client(repos, vault, settings)
        target = str(lead.get("email") or "").strip()
        msg = OutboundMessage(
            to=target,
            subject=subject,
            body=body,
            lead_id=lead.get("id"),
            message_id=message_id,
            thread_id=thread_id,
            in_reply_to=in_reply_to,
            dry_run=dry_run,
        )
        if oauth_client.is_configured:
            return await oauth_client.send(msg)
        smtp_adapter = await build_gmail_smtp_adapter(repos, vault)
        return await smtp_adapter.send(msg)

    if channel == "whatsapp_click":
        adapter = WhatsAppClickAdapter()
        return await adapter.send(
            OutboundMessage(
                to=str(lead.get("phone") or ""),
                body=body,
                lead_id=lead.get("id"),
                message_id=message_id,
            )
        )

    if channel == "whatsapp_baileys":
        client = await build_baileys_client(repos, vault, settings)
        return await client.send(
            OutboundMessage(
                to=str(lead.get("phone") or ""),
                body=body,
                lead_id=lead.get("id"),
                message_id=message_id,
                dry_run=dry_run,
            )
        )

    if channel in ("linkedin_dm", "instagram_dm"):
        socials = lead.get("socials") if isinstance(lead.get("socials"), dict) else {}
        linkedin_url = socials.get("linkedin") or lead.get("linkedin_url")
        instagram_val = socials.get("instagram") or lead.get("instagram_handle")
        profile_url = linkedin_url if channel == "linkedin_dm" else instagram_val
        target = str(profile_url or instagram_val or lead.get("business_name") or "")
        adapter_dm = SocialDMAdapter(channel)
        return await adapter_dm.send(
            OutboundMessage(
                to=target,
                body=body,
                lead_id=lead.get("id"),
                message_id=message_id,
                profile_url=str(profile_url) if profile_url and str(profile_url).startswith("http") else None,
            )
        )

    if channel == "telegram_stub":
        return await TelegramStubAdapter().send(
            OutboundMessage(to=str(lead.get("phone") or lead.get("email") or ""), body=body)
        )

    if channel == "sms_stub":
        return await AndroidSmsStubAdapter().send(
            OutboundMessage(to=str(lead.get("phone") or ""), body=body)
        )

    return SendResult(
        ok=False,
        channel=channel,
        status="failed",
        error=f"Unsupported channel: {channel}",
    )
