"""Routes that expose Smart Nudge payloads."""

from datetime import datetime, timezone

from fastapi import APIRouter

from ..models.nudge import InAppNudgeResponse, OutboundNudgeResponse
from ..services.nudges import (
    apply_in_app_policy_guardrails,
    apply_outbound_policy_guardrails,
    build_outbound_nudge_from_in_app,
    choose_in_app_nudge,
)
from ..storage import (
    list_entries,
    outbound_nudge_sent_today,
    record_outbound_nudge_delivery,
)

router = APIRouter()


@router.get("/nudges/in-app", response_model=InAppNudgeResponse)
def get_in_app_nudge() -> InAppNudgeResponse:
    entries = list_entries()
    if not entries:
        return InAppNudgeResponse(nudge=None)

    now = datetime.now(timezone.utc)
    chosen = choose_in_app_nudge(entries, now=now)
    return InAppNudgeResponse(nudge=apply_in_app_policy_guardrails(chosen))


@router.get("/nudges/outbound", response_model=OutboundNudgeResponse)
def get_outbound_nudge() -> OutboundNudgeResponse:
    entries = list_entries()
    if not entries:
        return OutboundNudgeResponse(nudge=None)

    now = datetime.now(timezone.utc)
    if outbound_nudge_sent_today(now=now):
        return OutboundNudgeResponse(nudge=None)

    chosen_in_app = choose_in_app_nudge(entries, now=now)
    outbound = build_outbound_nudge_from_in_app(chosen_in_app, now=now)
    compliant = apply_outbound_policy_guardrails(outbound)
    record_outbound_nudge_delivery(now=now)
    return OutboundNudgeResponse(nudge=compliant)
