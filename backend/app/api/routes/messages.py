"""Omnichannel message listing, drafting, sending, and inbound simulation routes."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.config import Settings
from app.dependencies import (
    get_alert_service,
    get_app_settings,
    get_autonomy_engine,
    get_repos,
    get_sales_brain,
    get_vault,
    require_auth,
)
from app.repositories.base import RepositorySet
from app.repositories.sqlite._utils import utc_now_iso
from app.schemas.messages import (
    InboundSimulateRequest,
    MessageDraftRequest,
    MessageListResponse,
    MessageResponse,
)
from app.security.crypto import SecretVault
from app.services.alerts import AlertService
from app.services.autonomy import AutonomyEngine, evaluate_rate_warning, route_outbound_action
from app.services.channels.dispatcher import dispatch_outbound_message
from app.services.channels.social_dm import build_dm_draft
from app.services.channels.whatsapp_click import build_wame_url
from app.services.language import resolve_lead_language
from app.services.sales_brain import SalesBrain, select_best_service, validate_pricing_guardrails

router = APIRouter(prefix="/messages", tags=["messages"], dependencies=[Depends(require_auth)])


@router.get("", response_model=MessageListResponse)
async def list_messages(
    lead_id: str | None = Query(default=None),
    deal_id: str | None = Query(default=None),
    channel: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    repos: RepositorySet = Depends(get_repos),
) -> MessageListResponse:
    items, total = await repos.messages.list(
        lead_id=lead_id,
        deal_id=deal_id,
        channel=channel,
        status=status_filter,
        limit=limit,
        offset=offset,
    )
    return MessageListResponse(
        items=[MessageResponse(**item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/draft", response_model=dict[str, Any], status_code=status.HTTP_201_CREATED)
async def draft_message(
    payload: MessageDraftRequest,
    repos: RepositorySet = Depends(get_repos),
    sales_brain: SalesBrain = Depends(get_sales_brain),
    alerts: AlertService = Depends(get_alert_service),
) -> dict[str, Any]:
    """Draft an outbound message, build wa.me / DM metadata, and route via AutonomyEngine."""
    lead = await repos.leads.get(payload.lead_id)
    if not lead:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found.")
    if lead.get("do_not_contact"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Lead is opted out (do_not_contact=1). Outbound drafting is blocked.",
        )

    service = None
    if payload.service_id:
        service = await repos.services.get(payload.service_id)
    elif payload.deal_id:
        deal = await repos.deals.get(payload.deal_id)
        if deal and deal.get("service_id"):
            service = await repos.services.get(deal["service_id"])
    if not service:
        lead_deals, _ = await repos.deals.list(lead_id=lead["id"], limit=1)
        if lead_deals and lead_deals[0].get("service_id"):
            service = await repos.services.get(lead_deals[0]["service_id"])
    if not service:
        active_services = await repos.services.list(active_only=True)
        if active_services:
            service = select_best_service(lead, active_services)

    subject = payload.subject
    body = payload.body
    language = resolve_lead_language(lead)
    guardrails_dict: dict[str, Any] = {}

    if not body:
        if service:
            strategy = await sales_brain.strategize_lead(
                lead=lead,
                service_id=service["id"],
                channel=payload.channel,
            )
            subject = subject or strategy.get("subject")
            body = str(strategy.get("body") or "")
            language = strategy.get("language") or language
        else:
            subject = subject or f"Quick idea for {lead.get('business_name')}"
            body = (
                f"Hi {lead.get('contact_name') or lead.get('business_name')}, "
                "I'd love to share a practical idea to help grow your business online."
            )

    if service and payload.proposed_price is not None:
        g = validate_pricing_guardrails(
            service=service,
            proposed_price=payload.proposed_price,
            currency=str(service.get("currency") or "INR"),
        )
        guardrails_dict = g.to_dict()

    metadata: dict[str, Any] = {"guardrails": guardrails_dict}
    if payload.proposed_price is not None:
        metadata["proposed_price"] = payload.proposed_price
    if payload.channel == "whatsapp_click":
        metadata["wame_url"] = build_wame_url(str(lead.get("phone") or ""), body)
    elif payload.channel in ("linkedin_dm", "instagram_dm"):
        socials = lead.get("socials") if isinstance(lead.get("socials"), dict) else {}
        linkedin_url = socials.get("linkedin") or lead.get("linkedin_url")
        instagram_val = socials.get("instagram") or lead.get("instagram_handle")
        profile_url = linkedin_url if payload.channel == "linkedin_dm" else instagram_val
        metadata["social_dm"] = build_dm_draft(
            payload.channel,
            body,
            profile_url=str(profile_url) if profile_url and str(profile_url).startswith("http") else None,
            handle=instagram_val,
        )

    settings_map = await repos.settings.get_all()
    decision = route_outbound_action(
        is_initial_outreach=True,
        has_pricing=payload.proposed_price is not None,
        guardrails=guardrails_dict,
        is_opted_out=bool(lead.get("do_not_contact")),
        outreach_paused=bool(settings_map.get("outreach_paused", False)),
        require_approval_initial=bool(settings_map.get("require_approval_initial_outreach", True)),
        require_approval_pricing=bool(settings_map.get("require_approval_pricing", True)),
    )

    msg_status = "pending_approval" if decision.mode == "queue_approval" else "draft"
    message = await repos.messages.create(
        {
            "lead_id": lead["id"],
            "deal_id": payload.deal_id,
            "channel": payload.channel,
            "direction": "outbound",
            "status": msg_status,
            "subject": subject,
            "body": body,
            "language": language,
            "intent": "initial_outreach",
            "is_autonomous": False,
            "metadata": metadata,
        }
    )

    approval = None
    if decision.mode == "queue_approval":
        approval = await repos.approvals.create(
            {
                "lead_id": lead["id"],
                "deal_id": payload.deal_id,
                "message_id": message["id"],
                "action_type": decision.action_type or "initial_outreach",
                "reason": decision.reason,
                "risk_flags": decision.risk_flags,
                "proposed_payload": {
                    "channel": payload.channel,
                    "subject": subject,
                    "body": body,
                    "proposed_price": payload.proposed_price,
                    "guardrails": guardrails_dict,
                    "wame_url": metadata.get("wame_url"),
                },
                "status": "pending",
            }
        )
        await alerts.notify(
            "New Approval Draft",
            f"Draft ready for {lead.get('business_name')} ({payload.channel}).",
            severity="info",
            metadata={"lead_id": lead["id"], "approval_id": approval["id"]},
        )

    return {
        "message": MessageResponse(**message).model_dump(),
        "approval": approval,
        "routing": {
            "mode": decision.mode,
            "action_type": decision.action_type,
            "reason": decision.reason,
            "risk_flags": decision.risk_flags,
        },
        "action_url": metadata.get("wame_url") or (metadata.get("social_dm") or {}).get("target_url"),
    }


@router.post("/{message_id}/send", response_model=dict[str, Any])
async def send_message(
    message_id: str,
    dry_run: bool = Query(default=False),
    repos: RepositorySet = Depends(get_repos),
    vault: SecretVault = Depends(get_vault),
    settings: Settings = Depends(get_app_settings),
    alerts: AlertService = Depends(get_alert_service),
) -> dict[str, Any]:
    """Send an approved/draft message via its configured channel adapter."""
    message = await repos.messages.get(message_id)
    if not message:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found.")

    lead = await repos.leads.get(message["lead_id"])
    if not lead:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found.")
    if lead.get("do_not_contact"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Lead is opted out (do_not_contact=1). Sending is blocked.",
        )

    result = await dispatch_outbound_message(
        repos=repos,
        vault=vault,
        settings=settings,
        channel=message["channel"],
        lead=lead,
        subject=message.get("subject"),
        body=message["body"],
        message_id=message["id"],
        thread_id=message.get("thread_id"),
        in_reply_to=message.get("in_reply_to"),
        dry_run=dry_run,
    )

    new_status = result.status if result.ok else "failed"
    updated_metadata = {**(message.get("metadata") or {}), **result.metadata}
    if result.action_url:
        updated_metadata["action_url"] = result.action_url

    updated = await repos.messages.update(
        message_id,
        {
            "status": new_status,
            "external_message_id": result.external_message_id or message.get("external_message_id"),
            "thread_id": result.thread_id or message.get("thread_id"),
            "error_message": result.error,
            "metadata": updated_metadata,
            "sent_at": utc_now_iso() if new_status == "sent" else message.get("sent_at"),
        },
    )

    rate_warning = None
    if new_status == "sent":
        deal = await repos.deals.get(message["deal_id"]) if message.get("deal_id") else None
        if not deal:
            lead_deals, _ = await repos.deals.list(lead_id=lead["id"], limit=1)
            deal = lead_deals[0] if lead_deals else None
        await repos.analytics.record_event(
            {
                "event_type": "send",
                "channel": message["channel"],
                "service_id": deal.get("service_id") if deal else None,
                "strategy_tag": deal.get("strategy_tag") if deal else None,
                "lead_id": lead["id"],
                "deal_id": message.get("deal_id") or (deal.get("id") if deal else None),
            }
        )
        if lead.get("status") in ("new", "enriched", "strategized"):
            await repos.leads.update(lead["id"], {"status": "contacted"})
        await alerts.emit_event("message_sent", {"message_id": message_id, "lead_id": lead["id"]})

        if message["channel"] == "gmail":
            today_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
            gmail_today = await repos.analytics.count_events_since(
                event_type="send",
                since_iso=today_start,
                channel="gmail",
            )
            warn = evaluate_rate_warning(
                channel="gmail",
                sent_today=gmail_today,
                safe_threshold=int(await repos.settings.get("gmail_daily_warn_threshold", 40)),
                daily_cap=int(await repos.settings.get("daily_send_limit", 100)),
            )
            if warn.level != "none":
                rate_warning = warn.to_dict()

    return {
        "ok": result.ok,
        "status": new_status,
        "action_url": result.action_url,
        "error": result.error,
        "message": MessageResponse(**updated).model_dump() if updated else None,
        "rate_warning": rate_warning,
    }


@router.post("/inbound/simulate", response_model=dict[str, Any])
async def simulate_inbound_message(
    payload: InboundSimulateRequest,
    repos: RepositorySet = Depends(get_repos),
    autonomy: AutonomyEngine = Depends(get_autonomy_engine),
) -> dict[str, Any]:
    """Simulate an inbound customer reply (runs opt-out check -> Sales Brain -> autonomy router)."""
    lead = await repos.leads.get(payload.lead_id)
    if not lead:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found.")

    result = await autonomy.handle_inbound_message(
        lead=lead,
        channel=payload.channel,
        body=payload.body,
        subject=payload.subject,
        deal_id=payload.deal_id,
        external_message_id=payload.external_message_id,
        metadata={"simulated": True},
    )
    return result
