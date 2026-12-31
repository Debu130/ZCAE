"""Autonomy engine: deterministic opt-out detection, draft-vs-auto router, rate warnings."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.repositories.base import RepositorySet
from app.services.alerts import AlertService
from app.services.sales_brain import SalesBrain, select_best_service

DEFAULT_OPT_OUT_KEYWORDS: tuple[str, ...] = (
    "stop",
    "unsubscribe",
    "remove me",
    "remove my email",
    "do not contact",
    "don't contact",
    "dont contact",
    "do not email",
    "don't email",
    "dont email",
    "not interested",
    "no thanks",
    "opt out",
    "opt-out",
    "leave me alone",
    "spam",
    "band karo",
    "mat bhejo",
    "nahi chahiye",
    "nhi chahiye",
    "call mat karo",
    "message mat karo",
    "msg mat karo",
    "email mat karo",
    "baat nahi karni",
)

_HIGH_RISK_INTENTS = frozenset(
    {
        "pricing",
        "discount",
        "negotiation",
        "contract",
        "legal",
        "escalation",
        "objection_escalated",
        "refund",
        "complaint",
    }
)

_CONTEXT_SENSITIVE_PATTERNS: dict[str, re.Pattern[str]] = {
    # Match standalone/directive "stop" (e.g. "stop", "stop.", "please stop", "stop emailing me")
    # without firing on "stop losing customers" or "can't stop growing".
    "stop": re.compile(
        r"\bstop(?:\s+(?:emailing|emails?|messaging|messages?|msgs?|contacting|calling|calls?|"
        r"sending|spamming|reaching|texting|texts?|whatsapp|me|us|it|this|please|now|"
        r"immediately|asap|right\s+now)\b|\s*[.!,]*$)"
    ),
    # Match standalone "spam" or explicit spam accusations, not "landed in my spam folder".
    "spam": re.compile(
        r"^\s*spam[\s.!,]*$"
        r"|\b(?:this\s+is|it'?s|mark(?:ed)?\s+as|report(?:ing)?\s+(?:as\s+)?|stop|don'?t|dont|no|quit)"
        r"\s+spam(?:ming)?\b"
        r"|\bspam(?:ming)?\s+(?:me|us|emails?|messages?|msgs?)\b"
    ),
    # Match "not interested" unless qualified with an alternative category like "not interested in cheap agencies".
    "not interested": re.compile(
        r"\bnot\s+interested\b(?!\s+in\s+(?!this\b|your\s+"
        r"(?:offer|service|services|package|pitch|proposal|email|emails|message|messages)\b))"
    ),
}


def detect_opt_out(
    text: str,
    *,
    extra_keywords: list[str] | None = None,
) -> tuple[bool, str | None]:
    """Deterministic opt-out keyword detector. Must run BEFORE AI classification."""
    cleaned = (text or "").strip().lower()
    if not cleaned:
        return False, None

    keywords = list(DEFAULT_OPT_OUT_KEYWORDS)
    if extra_keywords:
        for kw in extra_keywords:
            norm = str(kw).strip().lower()
            if norm and norm not in keywords:
                keywords.append(norm)

    for kw in keywords:
        pattern = _CONTEXT_SENSITIVE_PATTERNS.get(kw)
        if pattern is not None:
            if pattern.search(cleaned):
                return True, kw
        elif kw in cleaned:
            return True, kw

    return False, None


@dataclass(slots=True)
class RateWarning:
    level: str  # "none" | "caution" | "high"
    channel: str
    sent_today: int
    safe_threshold: int
    daily_cap: int
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "level": self.level,
            "channel": self.channel,
            "sent_today": self.sent_today,
            "safe_threshold": self.safe_threshold,
            "daily_cap": self.daily_cap,
            "message": self.message,
        }


def evaluate_rate_warning(
    *,
    channel: str = "gmail",
    sent_today: int,
    safe_threshold: int = 40,
    daily_cap: int = 100,
) -> RateWarning:
    """Non-blocking Gmail-safe rate warning evaluator."""
    safe = max(1, int(safe_threshold))
    cap = max(safe, int(daily_cap))
    sent = max(0, int(sent_today))

    if sent >= cap:
        return RateWarning(
            level="high",
            channel=channel,
            sent_today=sent,
            safe_threshold=safe,
            daily_cap=cap,
            message=(
                f"Daily {channel} send cap reached ({sent}/{cap}). "
                f"High deliverability/rate-limit risk for personal Gmail accounts."
            ),
        )
    if sent >= safe:
        return RateWarning(
            level="high",
            channel=channel,
            sent_today=sent,
            safe_threshold=safe,
            daily_cap=cap,
            message=(
                f"Sent {sent} {channel} messages today, exceeding the safe threshold ({safe}). "
                "Consider slowing down to protect sender reputation."
            ),
        )
    if sent >= int(safe * 0.75):
        return RateWarning(
            level="caution",
            channel=channel,
            sent_today=sent,
            safe_threshold=safe,
            daily_cap=cap,
            message=(
                f"Approaching safe daily {channel} threshold ({sent}/{safe}). "
                "Keep replies personalized and well-spaced."
            ),
        )
    return RateWarning(
        level="none",
        channel=channel,
        sent_today=sent,
        safe_threshold=safe,
        daily_cap=cap,
        message="",
    )


@dataclass(slots=True)
class RoutingDecision:
    mode: str  # "send_autonomous" | "queue_approval" | "block_dnc" | "block_paused"
    action_type: str | None = None
    reason: str = ""
    risk_flags: list[str] = field(default_factory=list)


def route_outbound_action(
    *,
    is_initial_outreach: bool = False,
    intent: str | None = None,
    has_pricing: bool = False,
    has_discount: bool = False,
    has_contract: bool = False,
    guardrails: dict[str, Any] | None = None,
    is_opted_out: bool = False,
    outreach_paused: bool = False,
    require_approval_initial: bool = True,
    require_approval_pricing: bool = True,
    auto_reply_standard: bool = True,
    sends_today: int = 0,
    daily_send_limit: int = 100,
) -> RoutingDecision:
    """Decide whether an outbound message can send autonomously or requires approval."""
    if is_opted_out:
        return RoutingDecision(
            mode="block_dnc",
            reason="Lead is opted out (do_not_contact=1). Outbound messaging is blocked.",
            risk_flags=["do_not_contact"],
        )

    risk_flags: list[str] = []
    guard = guardrails or {}
    if guard.get("below_floor"):
        risk_flags.append("below_floor_price")
    if guard.get("exceeds_max_discount"):
        risk_flags.append("exceeds_max_discount")

    if guard.get("below_floor") or guard.get("exceeds_max_discount"):
        return RoutingDecision(
            mode="queue_approval",
            action_type="guardrail_violation",
            reason="Proposed quote violates service floor price or max discount guardrails.",
            risk_flags=risk_flags,
        )

    if has_contract or (intent or "").lower() in ("contract", "legal"):
        risk_flags.append("contract_terms")
        return RoutingDecision(
            mode="queue_approval",
            action_type="contract",
            reason="Contract or legal terms require human approval before sending.",
            risk_flags=risk_flags,
        )

    if (intent or "").lower() in ("escalation", "objection_escalated", "complaint", "refund"):
        risk_flags.append("escalated_objection")
        return RoutingDecision(
            mode="queue_approval",
            action_type="escalation",
            reason="Escalated objection or sensitive inquiry requires human review.",
            risk_flags=risk_flags,
        )

    if has_discount:
        risk_flags.append("discount_offer")
        return RoutingDecision(
            mode="queue_approval",
            action_type="discount",
            reason="Discount offers require human approval before sending.",
            risk_flags=risk_flags,
        )

    if (has_pricing or (intent or "").lower() in ("pricing", "negotiation")) and require_approval_pricing:
        risk_flags.append("pricing_quote")
        return RoutingDecision(
            mode="queue_approval",
            action_type="pricing",
            reason="Pricing or negotiation message requires human approval.",
            risk_flags=risk_flags,
        )

    if is_initial_outreach and require_approval_initial:
        return RoutingDecision(
            mode="queue_approval",
            action_type="initial_outreach",
            reason="Initial outreach drafts require human approval before sending.",
            risk_flags=["initial_outreach"],
        )

    if outreach_paused:
        return RoutingDecision(
            mode="queue_approval",
            action_type="escalation",
            reason="Outreach engine is paused; message queued instead of auto-sending.",
            risk_flags=["outreach_paused"],
        )

    if sends_today >= max(1, daily_send_limit):
        return RoutingDecision(
            mode="queue_approval",
            action_type="escalation",
            reason=f"Daily send limit reached ({sends_today}/{daily_send_limit}); queued for review.",
            risk_flags=["daily_limit_reached"],
        )

    if auto_reply_standard and (intent or "").lower() not in _HIGH_RISK_INTENTS:
        return RoutingDecision(
            mode="send_autonomous",
            reason="Standard reply / routine follow-up eligible for autonomous send.",
            risk_flags=[],
        )

    return RoutingDecision(
        mode="queue_approval",
        action_type="escalation",
        reason="Auto-reply disabled or non-standard intent; queued for human review.",
        risk_flags=["manual_review"],
    )


class AutonomyEngine:
    """Coordinates inbound reply handling: opt-out first, Sales Brain, routing, approvals."""

    def __init__(
        self,
        *,
        repos: RepositorySet,
        sales_brain: SalesBrain,
        alerts: AlertService,
    ) -> None:
        self.repos = repos
        self.sales_brain = sales_brain
        self.alerts = alerts

    async def handle_inbound_message(
        self,
        *,
        lead: dict[str, Any],
        channel: str,
        body: str,
        subject: str | None = None,
        deal_id: str | None = None,
        external_message_id: str | None = None,
        thread_id: str | None = None,
        in_reply_to: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Process an inbound message deterministically with opt-out check BEFORE AI."""
        # Deduplicate by external_message_id when present.
        if external_message_id:
            existing = await self.repos.messages.get_by_external_id(external_message_id)
            if existing:
                return {"deduplicated": True, "inbound_message": existing, "opted_out": False}

        # Step 1: Deterministic opt-out detection BEFORE any AI call.
        extra_kw = await self.repos.settings.get("auto_opt_out_keywords", [])
        if not isinstance(extra_kw, list):
            extra_kw = []
        is_opt_out, matched_kw = detect_opt_out(body, extra_keywords=extra_kw)

        inbound_msg = await self.repos.messages.create(
            {
                "lead_id": lead["id"],
                "deal_id": deal_id,
                "channel": channel,
                "direction": "inbound",
                "status": "received",
                "subject": subject,
                "body": body,
                "language": lead.get("preferred_language") or "en",
                "external_message_id": external_message_id,
                "thread_id": thread_id,
                "in_reply_to": in_reply_to,
                "intent": "opt_out" if is_opt_out else None,
                "metadata": {
                    **(metadata or {}),
                    "opt_out_trigger": is_opt_out,
                    "opt_out_keyword": matched_kw,
                },
            }
        )

        # Record analytics reply event.
        strategy_tag = None
        service_id = None
        deal = await self.repos.deals.get(deal_id) if deal_id else None
        if not deal:
            lead_deals, _ = await self.repos.deals.list(lead_id=lead["id"], limit=1)
            deal = lead_deals[0] if lead_deals else None
        if deal:
            strategy_tag = deal.get("strategy_tag")
            service_id = deal.get("service_id")

        await self.repos.analytics.record_event(
            {
                "event_type": "reply",
                "channel": channel,
                "service_id": service_id,
                "strategy_tag": strategy_tag,
                "lead_id": lead["id"],
                "deal_id": deal_id or (deal.get("id") if deal else None),
            }
        )

        if is_opt_out:
            reason = f"Auto opt-out keyword detected: '{matched_kw}'"
            updated_lead = await self.repos.leads.mark_opt_out(lead["id"], reason)
            cancelled = await self.repos.deals.cancel_followups_for_lead(lead["id"])
            await self.repos.audit.log(
                actor="autonomy_engine",
                action="lead_auto_opted_out",
                entity_type="lead",
                entity_id=lead["id"],
                details={"keyword": matched_kw, "cancelled_followups": cancelled},
            )
            await self.alerts.notify(
                "Lead Opted Out",
                f"{lead.get('business_name') or lead['id']} opted out ({matched_kw}).",
                severity="warning",
                metadata={"lead_id": lead["id"], "keyword": matched_kw},
                dispatch_external=True,
            )
            return {
                "deduplicated": False,
                "opted_out": True,
                "opt_out_keyword": matched_kw,
                "inbound_message": inbound_msg,
                "lead": updated_lead,
                "outbound_message": None,
                "approval": None,
                "routing": {"mode": "block_dnc", "reason": reason},
            }

        # Advance lead status if currently new/enriched/strategized/contacted.
        if lead.get("status") in ("new", "enriched", "strategized", "contacted"):
            await self.repos.leads.update(lead["id"], {"status": "replied"})

        # Resolve service for Sales Brain reply drafting.
        service = None
        if service_id:
            service = await self.repos.services.get(service_id)
        if not service:
            all_services = await self.repos.services.list(active_only=True)
            if all_services:
                service = select_best_service(lead, all_services)
        if not service:
            return {
                "deduplicated": False,
                "opted_out": False,
                "inbound_message": inbound_msg,
                "outbound_message": None,
                "approval": None,
                "routing": {"mode": "manual", "reason": "No active service catalog entry found."},
            }

        reply = await self.sales_brain.draft_reply(
            lead=lead,
            service=service,
            inbound_message=body,
            channel=channel,
        )
        intent = reply.get("intent") or "general_reply"
        await self.repos.messages.update(inbound_msg["id"], {"intent": intent})

        # Compute routing decision.
        settings_map = await self.repos.settings.get_all()
        today_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
        sends_today = await self.repos.analytics.count_events_since(
            event_type="send",
            since_iso=today_start,
        )
        guardrails = reply.get("guardrails") or {}
        has_pricing = reply.get("proposed_price") is not None or "price" in intent.lower() or "pricing" in intent.lower()
        has_discount = "discount" in body.lower() or "discount" in intent.lower() or bool(guardrails.get("exceeds_max_discount"))
        has_contract = any(w in body.lower() for w in ("contract", "agreement", "nda", "terms and conditions", "invoice"))

        decision = route_outbound_action(
            is_initial_outreach=False,
            intent=intent,
            has_pricing=has_pricing,
            has_discount=has_discount,
            has_contract=has_contract,
            guardrails=guardrails,
            is_opted_out=bool(lead.get("do_not_contact")),
            outreach_paused=bool(settings_map.get("outreach_paused", False)),
            require_approval_initial=bool(settings_map.get("require_approval_initial_outreach", True)),
            require_approval_pricing=bool(settings_map.get("require_approval_pricing", True)),
            auto_reply_standard=bool(settings_map.get("auto_reply_standard", True)),
            sends_today=sends_today,
            daily_send_limit=int(settings_map.get("daily_send_limit", 100)),
        )

        outbound_status = "pending_approval" if decision.mode == "queue_approval" else "approved"
        outbound_msg = await self.repos.messages.create(
            {
                "lead_id": lead["id"],
                "deal_id": deal_id,
                "channel": channel,
                "direction": "outbound",
                "status": outbound_status,
                "subject": reply.get("subject") or (f"Re: {subject}" if subject else None),
                "body": reply.get("body") or "",
                "language": reply.get("language") or "en",
                "thread_id": thread_id or inbound_msg.get("thread_id"),
                "in_reply_to": external_message_id or inbound_msg.get("id"),
                "intent": intent,
                "is_autonomous": decision.mode == "send_autonomous",
                "metadata": {
                    "ai_provider": reply.get("ai_provider"),
                    "ai_model": reply.get("ai_model"),
                    "proposed_price": reply.get("proposed_price"),
                    "guardrails": guardrails,
                },
            }
        )

        approval = None
        if decision.mode == "queue_approval":
            approval = await self.repos.approvals.create(
                {
                    "lead_id": lead["id"],
                    "deal_id": deal_id,
                    "message_id": outbound_msg["id"],
                    "action_type": decision.action_type or "escalation",
                    "reason": decision.reason,
                    "risk_flags": decision.risk_flags,
                    "proposed_payload": {
                        "channel": channel,
                        "subject": outbound_msg.get("subject"),
                        "body": outbound_msg.get("body"),
                        "proposed_price": reply.get("proposed_price"),
                        "guardrails": guardrails,
                        "trigger_message": body,
                    },
                    "status": "pending",
                }
            )
            await self.alerts.notify(
                "Approval Needed",
                f"{lead.get('business_name') or lead['id']}: {decision.reason}",
                severity="warning" if decision.action_type == "guardrail_violation" else "info",
                metadata={"lead_id": lead["id"], "approval_id": approval["id"], "action_type": decision.action_type},
                dispatch_external=True,
            )
        else:
            await self.alerts.emit_event(
                "reply_received",
                {"lead_id": lead["id"], "message_id": inbound_msg["id"], "autonomous_reply_id": outbound_msg["id"]},
            )

        return {
            "deduplicated": False,
            "opted_out": False,
            "inbound_message": inbound_msg,
            "outbound_message": outbound_msg,
            "approval": approval,
            "routing": {
                "mode": decision.mode,
                "action_type": decision.action_type,
                "reason": decision.reason,
                "risk_flags": decision.risk_flags,
            },
        }
