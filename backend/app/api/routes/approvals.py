"""Human-in-the-loop Approval Queue endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.config import Settings
from app.dependencies import (
    get_alert_service,
    get_app_settings,
    get_repos,
    get_vault,
    require_auth,
)
from app.repositories.base import RepositorySet
from app.repositories.sqlite._utils import utc_now_iso
from app.schemas.approvals import (
    ApprovalDecisionRequest,
    ApprovalEditApproveRequest,
    ApprovalListResponse,
    ApprovalResponse,
)
from app.security.crypto import SecretVault
from app.services.alerts import AlertService
from app.services.channels.dispatcher import dispatch_outbound_message

router = APIRouter(prefix="/approvals", tags=["approvals"], dependencies=[Depends(require_auth)])


@router.get("", response_model=ApprovalListResponse)
async def list_approvals(
    status_filter: str | None = Query(default="pending", alias="status"),
    lead_id: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    repos: RepositorySet = Depends(get_repos),
) -> ApprovalListResponse:
    items, total = await repos.approvals.list(
        status=status_filter,
        lead_id=lead_id,
        limit=limit,
        offset=offset,
    )
    return ApprovalListResponse(
        items=[ApprovalResponse(**item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


async def _dispatch_approved_message(
    *,
    approval: dict[str, Any],
    repos: RepositorySet,
    vault: SecretVault,
    settings: Settings,
    alerts: AlertService,
    subject_override: str | None = None,
    body_override: str | None = None,
) -> dict[str, Any]:
    msg_id = approval.get("message_id")
    if not msg_id:
        return {"sent": False, "reason": "no_linked_message"}

    message = await repos.messages.get(msg_id)
    if not message:
        return {"sent": False, "reason": "message_not_found"}

    subject = subject_override if subject_override is not None else message.get("subject")
    body = body_override if body_override is not None else message["body"]

    await repos.messages.update(msg_id, {"subject": subject, "body": body, "status": "approved"})

    lead = await repos.leads.get(approval["lead_id"])
    if not lead or lead.get("do_not_contact"):
        return {"sent": False, "reason": "lead_opted_out_or_missing"}

    result = await dispatch_outbound_message(
        repos=repos,
        vault=vault,
        settings=settings,
        channel=message["channel"],
        lead=lead,
        subject=subject,
        body=body,
        message_id=msg_id,
        thread_id=message.get("thread_id"),
        in_reply_to=message.get("in_reply_to"),
    )

    new_status = result.status if result.ok else "failed"
    updated_meta = {**(message.get("metadata") or {}), **result.metadata}
    if result.action_url:
        updated_meta["action_url"] = result.action_url

    await repos.messages.update(
        msg_id,
        {
            "status": new_status,
            "external_message_id": result.external_message_id or message.get("external_message_id"),
            "thread_id": result.thread_id or message.get("thread_id"),
            "error_message": result.error,
            "metadata": updated_meta,
            "sent_at": utc_now_iso() if new_status == "sent" else None,
        },
    )

    if new_status == "sent":
        deal = await repos.deals.get(approval["deal_id"]) if approval.get("deal_id") else None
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
                "deal_id": approval.get("deal_id") or (deal.get("id") if deal else None),
            }
        )
        if lead.get("status") in ("new", "enriched", "strategized"):
            await repos.leads.update(lead["id"], {"status": "contacted"})
        await alerts.emit_event("message_sent", {"message_id": msg_id, "lead_id": lead["id"]})

    return {
        "sent": result.ok and new_status == "sent",
        "status": new_status,
        "action_url": result.action_url,
        "error": result.error,
    }


@router.post("/{approval_id}/approve", response_model=dict[str, Any])
async def approve_item(
    approval_id: str,
    payload: ApprovalDecisionRequest | None = None,
    repos: RepositorySet = Depends(get_repos),
    vault: SecretVault = Depends(get_vault),
    settings: Settings = Depends(get_app_settings),
    alerts: AlertService = Depends(get_alert_service),
) -> dict[str, Any]:
    approval = await repos.approvals.get(approval_id)
    if not approval:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval item not found.")
    if approval["status"] != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Approval item is already '{approval['status']}'.",
        )

    lead = await repos.leads.get(approval["lead_id"])
    if lead and lead.get("do_not_contact"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot approve outbound action for an opted-out lead.",
        )

    note = payload.note if payload else None
    updated = await repos.approvals.update(
        approval_id,
        {"status": "approved", "decision_note": note, "decided_at": utc_now_iso()},
    )
    await repos.audit.log(
        actor="user",
        action="approval_approved",
        entity_type="approval",
        entity_id=approval_id,
        details={"note": note or ""},
    )

    dispatch = await _dispatch_approved_message(
        approval=updated or approval,
        repos=repos,
        vault=vault,
        settings=settings,
        alerts=alerts,
    )
    await alerts.emit_event("approval_approved", {"approval_id": approval_id, "lead_id": approval["lead_id"]})
    return {"approval": ApprovalResponse(**(updated or approval)).model_dump(), "dispatch": dispatch}


@router.post("/{approval_id}/edit-approve", response_model=dict[str, Any])
async def edit_approve_item(
    approval_id: str,
    payload: ApprovalEditApproveRequest,
    repos: RepositorySet = Depends(get_repos),
    vault: SecretVault = Depends(get_vault),
    settings: Settings = Depends(get_app_settings),
    alerts: AlertService = Depends(get_alert_service),
) -> dict[str, Any]:
    approval = await repos.approvals.get(approval_id)
    if not approval:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval item not found.")
    if approval["status"] != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Approval item is already '{approval['status']}'.",
        )

    lead = await repos.leads.get(approval["lead_id"])
    if lead and lead.get("do_not_contact"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot approve outbound action for an opted-out lead.",
        )

    proposed = dict(approval.get("proposed_payload") or {})
    if payload.subject is not None:
        proposed["subject"] = payload.subject
    proposed["body"] = payload.body
    if payload.quoted_price is not None:
        proposed["proposed_price"] = payload.quoted_price
    if payload.discount_pct is not None:
        proposed["discount_pct"] = payload.discount_pct

    updated = await repos.approvals.update(
        approval_id,
        {
            "status": "edited_approved",
            "proposed_payload": proposed,
            "decision_note": payload.note,
            "decided_at": utc_now_iso(),
        },
    )
    await repos.audit.log(
        actor="user",
        action="approval_edited_approved",
        entity_type="approval",
        entity_id=approval_id,
        details={"note": payload.note or "", "quoted_price": payload.quoted_price},
    )

    dispatch = await _dispatch_approved_message(
        approval=updated or approval,
        repos=repos,
        vault=vault,
        settings=settings,
        alerts=alerts,
        subject_override=payload.subject,
        body_override=payload.body,
    )
    await alerts.emit_event("approval_approved", {"approval_id": approval_id, "lead_id": approval["lead_id"], "edited": True})
    return {"approval": ApprovalResponse(**(updated or approval)).model_dump(), "dispatch": dispatch}


@router.post("/{approval_id}/reject", response_model=dict[str, Any])
async def reject_item(
    approval_id: str,
    payload: ApprovalDecisionRequest | None = None,
    repos: RepositorySet = Depends(get_repos),
    alerts: AlertService = Depends(get_alert_service),
) -> dict[str, Any]:
    approval = await repos.approvals.get(approval_id)
    if not approval:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval item not found.")
    if approval["status"] != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Approval item is already '{approval['status']}'.",
        )

    note = payload.note if payload else None
    updated = await repos.approvals.update(
        approval_id,
        {"status": "rejected", "decision_note": note, "decided_at": utc_now_iso()},
    )
    if approval.get("message_id"):
        await repos.messages.update(approval["message_id"], {"status": "rejected"})

    await repos.audit.log(
        actor="user",
        action="approval_rejected",
        entity_type="approval",
        entity_id=approval_id,
        details={"note": note or ""},
    )
    await alerts.emit_event("approval_rejected", {"approval_id": approval_id, "lead_id": approval["lead_id"]})
    return {"approval": ApprovalResponse(**(updated or approval)).model_dump()}
