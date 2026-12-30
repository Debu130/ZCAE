"""Leads CRM CRUD, PDF upload, enrichment, strategy, and opt-out endpoints."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status

from app.config import Settings
from app.dependencies import (
    get_alert_service,
    get_app_settings,
    get_lead_worker,
    get_repos,
    get_sales_brain,
    require_auth,
)
from app.repositories.base import RepositorySet
from app.schemas.leads import (
    JobResponse,
    LeadCreateRequest,
    LeadDetailResponse,
    LeadListResponse,
    LeadOptOutRequest,
    LeadResponse,
    LeadUpdateRequest,
)
from app.services.alerts import AlertService
from app.services.dedup import compute_dedup_hash, normalize_email, normalize_phone
from app.services.enrichment import enrich_website
from app.services.pdf_pipeline import PDFValidationError, validate_pdf_bytes
from app.services.sales_brain import SalesBrain
from app.workers.lead_worker import LeadWorker

router = APIRouter(prefix="/leads", tags=["leads"], dependencies=[Depends(require_auth)])


_normalize_email = normalize_email
_normalize_phone = normalize_phone
_compute_dedup_hash = compute_dedup_hash


@router.get("", response_model=LeadListResponse)
async def list_leads(
    status_filter: str | None = Query(default=None, alias="status"),
    language: str | None = Query(default=None),
    service_id: str | None = Query(default=None),
    dnc: bool | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    repos: RepositorySet = Depends(get_repos),
) -> LeadListResponse:
    """List leads with filtering and pagination."""
    items, total = await repos.leads.list(
        status=status_filter,
        language=language,
        service_id=service_id,
        dnc=dnc,
        q=q,
        limit=limit,
        offset=offset,
    )
    return LeadListResponse(
        items=[LeadResponse(**item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=LeadResponse, status_code=status.HTTP_201_CREATED)
async def create_lead(
    payload: LeadCreateRequest,
    repos: RepositorySet = Depends(get_repos),
    alerts: AlertService = Depends(get_alert_service),
) -> LeadResponse:
    """Manually create a single lead with optional deduplication check."""
    email_norm = _normalize_email(payload.email)
    phone_norm = _normalize_phone(payload.phone)
    dedup_hash = _compute_dedup_hash(payload.business_name, payload.city)

    dedup_enabled = bool(await repos.settings.get("dedup_enabled", True))
    if dedup_enabled and not payload.skip_dedup:
        existing = await repos.leads.find_duplicate(
            email_normalized=email_norm,
            phone_normalized=phone_norm,
            dedup_hash=dedup_hash,
        )
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Duplicate lead already exists (id={existing['id']}).",
            )

    data = payload.model_dump(exclude={"skip_dedup"})
    data["email_normalized"] = email_norm
    data["phone_normalized"] = phone_norm
    data["dedup_hash"] = dedup_hash

    created = await repos.leads.create(data)
    await repos.audit.log(
        actor="user",
        action="lead_created",
        entity_type="lead",
        entity_id=created["id"],
        details={"business_name": created["business_name"]},
    )
    await alerts.emit_event("lead_created", {"lead_id": created["id"], "business_name": created["business_name"]})
    return LeadResponse(**created)


@router.get("/{lead_id}", response_model=LeadDetailResponse)
async def get_lead_detail(
    lead_id: str,
    repos: RepositorySet = Depends(get_repos),
) -> LeadDetailResponse:
    """Return full lead detail including linked deals and messages."""
    lead = await repos.leads.get(lead_id)
    if not lead:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found.")
    deals, _ = await repos.deals.list(lead_id=lead_id, limit=50)
    messages, _ = await repos.messages.list(lead_id=lead_id, limit=100)
    return LeadDetailResponse(**lead, deals=deals, messages=messages)


@router.patch("/{lead_id}", response_model=LeadResponse)
async def update_lead(
    lead_id: str,
    payload: LeadUpdateRequest,
    repos: RepositorySet = Depends(get_repos),
) -> LeadResponse:
    """Update lead fields, language override, status, or DNC flag."""
    existing = await repos.leads.get(lead_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found.")

    patch = payload.model_dump(exclude_unset=True)
    if "business_name" in patch or "city" in patch:
        patch["dedup_hash"] = _compute_dedup_hash(
            patch.get("business_name") or existing["business_name"],
            patch.get("city") if "city" in patch else existing["city"],
        )

    updated = await repos.leads.update(lead_id, patch)
    await repos.audit.log(
        actor="user",
        action="lead_updated",
        entity_type="lead",
        entity_id=lead_id,
        details={"fields": sorted(patch.keys())},
    )
    return LeadResponse(**updated)


@router.delete("/{lead_id}", status_code=status.HTTP_200_OK)
async def delete_lead(
    lead_id: str,
    repos: RepositorySet = Depends(get_repos),
) -> dict:
    """Delete a lead and cascade linked deals, messages, and approvals."""
    deleted = await repos.leads.delete(lead_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found.")
    await repos.audit.log(
        actor="user",
        action="lead_deleted",
        entity_type="lead",
        entity_id=lead_id,
    )
    return {"id": lead_id, "deleted": True}


@router.post("/{lead_id}/opt-out", response_model=LeadResponse)
async def opt_out_lead(
    lead_id: str,
    payload: LeadOptOutRequest | None = None,
    repos: RepositorySet = Depends(get_repos),
    alerts: AlertService = Depends(get_alert_service),
) -> LeadResponse:
    """Immediately flag lead as do-not-contact and cancel pending follow-ups."""
    reason = payload.reason if payload else "Manual opt-out"
    updated = await repos.leads.mark_opt_out(lead_id, reason)
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found.")

    cancelled_deals = await repos.deals.cancel_followups_for_lead(lead_id)
    await repos.analytics.record_event(
        {
            "event_type": "opt_out",
            "lead_id": lead_id,
        }
    )
    await repos.audit.log(
        actor="user",
        action="lead_opted_out",
        entity_type="lead",
        entity_id=lead_id,
        details={"reason": reason, "cancelled_deals": cancelled_deals},
    )
    await alerts.notify(
        "Lead Opted Out",
        f"{updated['business_name']} marked as do-not-contact ({reason}).",
        severity="warning",
        metadata={"lead_id": lead_id},
    )
    return LeadResponse(**updated)


@router.post("/upload-pdf", response_model=JobResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_pdf(
    file: UploadFile = File(...),
    sync: bool = Query(default=False, description="Process immediately before returning response"),
    settings: Settings = Depends(get_app_settings),
    repos: RepositorySet = Depends(get_repos),
    lead_worker: LeadWorker = Depends(get_lead_worker),
    alerts: AlertService = Depends(get_alert_service),
) -> JobResponse:
    """Upload a digital or scanned PDF containing business leads and enqueue sequential processing."""
    raw_bytes = await file.read()
    try:
        validate_pdf_bytes(raw_bytes, max_size_mb=settings.max_pdf_size_mb)
    except PDFValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    raw_name = (file.filename or "leads.pdf").replace("\\", "/")
    safe_name = Path(raw_name).name or "leads.pdf"
    if not safe_name.lower().endswith(".pdf"):
        safe_name = f"{safe_name}.pdf"

    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    stored_path = settings.upload_dir / f"{uuid.uuid4().hex}_{safe_name}"
    stored_path.write_bytes(raw_bytes)

    job = await repos.jobs.create(
        {
            "job_type": "pdf_import",
            "filename": safe_name,
            "file_path": str(stored_path),
            "status": "queued",
        }
    )
    await repos.audit.log(
        actor="user",
        action="pdf_uploaded",
        entity_type="job",
        entity_id=job["id"],
        details={"filename": safe_name, "size_bytes": len(raw_bytes)},
    )
    await alerts.emit_event(
        "job_queued",
        {"job_id": job["id"], "job_type": "pdf_import", "filename": safe_name},
    )

    if sync:
        finished = await lead_worker.run_job_now(job["id"])
        return JobResponse(**(finished or job))

    lead_worker.notify()
    return JobResponse(**job)


@router.post("/{lead_id}/enrich", response_model=LeadResponse)
async def enrich_lead(
    lead_id: str,
    repos: RepositorySet = Depends(get_repos),
    alerts: AlertService = Depends(get_alert_service),
) -> LeadResponse:
    """Run SSRF-safe public website/social enrichment for a single lead."""
    lead = await repos.leads.get(lead_id)
    if not lead:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found.")

    website = str(lead.get("website") or "").strip()
    if not website:
        updated = await repos.leads.update(
            lead_id,
            {
                "enrichment_status": "skipped",
                "enrichment": {"reason": "no_website", "pain_points": []},
            },
        )
        return LeadResponse(**updated)

    enrichment_status, data = await enrich_website(website)
    merged_socials = dict(lead.get("socials") or {})
    for k, v in (data.get("social_links") or {}).items():
        merged_socials.setdefault(k, v)

    patch: dict[str, Any] = {
        "enrichment": data,
        "enrichment_status": enrichment_status,
        "socials": merged_socials,
    }
    if enrichment_status == "success" and lead.get("status") == "new":
        patch["status"] = "enriched"

    updated = await repos.leads.update(lead_id, patch)
    await repos.audit.log(
        actor="user",
        action="lead_enriched",
        entity_type="lead",
        entity_id=lead_id,
        details={"enrichment_status": enrichment_status},
    )
    await alerts.emit_event(
        "lead_enriched",
        {"lead_id": lead_id, "enrichment_status": enrichment_status},
    )
    return LeadResponse(**updated)


@router.post("/{lead_id}/strategize")
async def strategize_lead(
    lead_id: str,
    service_id: str | None = Query(default=None),
    channel: str = Query(default="gmail"),
    repos: RepositorySet = Depends(get_repos),
    sales_brain: SalesBrain = Depends(get_sales_brain),
    alerts: AlertService = Depends(get_alert_service),
) -> dict[str, Any]:
    """Generate tailored sales strategy, service match, and initial outreach draft for a lead."""
    lead = await repos.leads.get(lead_id)
    if not lead:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found.")

    try:
        result = await sales_brain.strategize_lead(
            lead,
            service_id=service_id,
            channel=channel,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    service = result["service"]
    guardrails = result["guardrails"]

    deal = await repos.deals.create(
        {
            "lead_id": lead_id,
            "service_id": service["id"],
            "strategy_tag": result["strategy_tag"],
            "strategy_summary": result["strategy_summary"],
            "pain_points": result["pain_points"],
            "pitch_angle": result["pitch_angle"],
            "stage": "draft",
            "currency": service.get("currency") or "INR",
            "quoted_price": result.get("proposed_price"),
            "discount_pct": guardrails.get("discount_pct"),
        }
    )

    requires_approval = bool(guardrails.get("requires_approval"))
    msg_status = "pending_approval" if requires_approval else "draft"
    message = await repos.messages.create(
        {
            "lead_id": lead_id,
            "deal_id": deal["id"],
            "channel": channel,
            "direction": "outbound",
            "status": msg_status,
            "subject": result["subject"],
            "body": result["body"],
            "language": result["language"],
            "is_autonomous": False,
            "metadata": {
                "ai_provider": result["ai_provider"],
                "ai_model": result["ai_model"],
                "fallback_used": result["fallback_used"],
                "guardrails": guardrails,
            },
        }
    )

    approval_item: dict[str, Any] | None = None
    if requires_approval:
        approval_item = await repos.approvals.create(
            {
                "lead_id": lead_id,
                "deal_id": deal["id"],
                "message_id": message["id"],
                "action_type": "guardrail_violation"
                if (guardrails.get("below_floor") or guardrails.get("exceeds_max_discount"))
                else "pricing",
                "reason": "Proposed outreach draft triggered pricing/discount guardrails.",
                "risk_flags": guardrails.get("risk_flags") or [],
                "proposed_payload": {
                    "subject": result["subject"],
                    "body": result["body"],
                    "proposed_price": result.get("proposed_price"),
                },
                "status": "pending",
            }
        )

    lead_patch: dict[str, Any] = {}
    if not lead.get("language_override"):
        lead_patch["language"] = result["language"]
    if lead.get("status") in {"new", "enriched"}:
        lead_patch["status"] = "strategized"
    if lead_patch:
        await repos.leads.update(lead_id, lead_patch)

    await repos.audit.log(
        actor="system",
        action="lead_strategized",
        entity_type="deal",
        entity_id=deal["id"],
        details={
            "lead_id": lead_id,
            "service_slug": service.get("slug"),
            "ai_provider": result["ai_provider"],
            "fallback_used": result["fallback_used"],
        },
    )
    await alerts.emit_event(
        "lead_strategized",
        {
            "lead_id": lead_id,
            "deal_id": deal["id"],
            "service_name": service.get("name"),
            "strategy_tag": result["strategy_tag"],
        },
    )

    return {
        "lead_id": lead_id,
        "deal": deal,
        "message": message,
        "service": service,
        "guardrails": guardrails,
        "approval": approval_item,
        "ai_provider": result["ai_provider"],
        "ai_model": result["ai_model"],
        "fallback_used": result["fallback_used"],
        "warnings": result["warnings"],
    }
