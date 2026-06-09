"""Routes that expose Smart Nudge payloads."""

from datetime import datetime, timezone

from fastapi import APIRouter

from ..models.nudge import Day7KpiResponse, InAppNudgeResponse, OutboundNudgeResponse
from ..services.nudges import (
    apply_in_app_policy_guardrails,
    apply_experiment_metadata_to_in_app,
    apply_experiment_metadata_to_outbound,
    apply_outbound_policy_guardrails,
    build_day7_kpi_rows,
    build_experiment_assignment,
    build_outbound_nudge_from_in_app,
    choose_in_app_nudge,
    classify_behavior_segment,
    variant_for_segment,
)
from ..storage import (
    get_experiment_assignment,
    list_entries,
    list_nudge_telemetry,
    outbound_nudge_sent_today,
    record_nudge_telemetry,
    record_outbound_nudge_delivery,
    save_experiment_assignment,
)

router = APIRouter()


def _get_or_create_experiment_assignment(entries, now: datetime) -> dict:
    assignment = get_experiment_assignment()
    if assignment is not None:
        return assignment
    assignment = build_experiment_assignment(entries, now=now)
    save_experiment_assignment(assignment)
    return assignment


@router.get("/nudges/in-app", response_model=InAppNudgeResponse)
def get_in_app_nudge() -> InAppNudgeResponse:
    entries = list_entries()
    if not entries:
        return InAppNudgeResponse(nudge=None)

    now = datetime.now(timezone.utc)
    segment = classify_behavior_segment(entries, now=now)
    assignment = _get_or_create_experiment_assignment(entries, now=now)
    if assignment["holdout"]:
        record_nudge_telemetry(
            {
                "timestamp": now.isoformat(),
                "channel": "in_app",
                "variant": "holdout",
                "holdout": True,
                "cohort_start": assignment["cohort_start"],
                "evaluation_window_end": assignment["evaluation_window_end"],
            }
        )
        return InAppNudgeResponse(nudge=None)

    variant = variant_for_segment(assignment, segment)
    chosen = choose_in_app_nudge(
        entries,
        now=now,
        segment_override=segment,
        allow_surprise_reward=variant == "surprise_reward",
    )
    decorated = apply_experiment_metadata_to_in_app(chosen, assignment, segment)
    compliant = apply_in_app_policy_guardrails(decorated)
    record_nudge_telemetry(
        {
            "timestamp": now.isoformat(),
            "channel": "in_app",
            "variant": variant,
            "holdout": False,
            "cohort_start": assignment["cohort_start"],
            "evaluation_window_end": assignment["evaluation_window_end"],
            "segment": segment,
            "nudge_id": compliant.id,
        }
    )
    return InAppNudgeResponse(nudge=compliant)


@router.get("/nudges/outbound", response_model=OutboundNudgeResponse)
def get_outbound_nudge() -> OutboundNudgeResponse:
    entries = list_entries()
    if not entries:
        return OutboundNudgeResponse(nudge=None)

    now = datetime.now(timezone.utc)
    segment = classify_behavior_segment(entries, now=now)
    assignment = _get_or_create_experiment_assignment(entries, now=now)
    if assignment["holdout"]:
        record_nudge_telemetry(
            {
                "timestamp": now.isoformat(),
                "channel": "outbound",
                "variant": "holdout",
                "holdout": True,
                "cohort_start": assignment["cohort_start"],
                "evaluation_window_end": assignment["evaluation_window_end"],
            }
        )
        return OutboundNudgeResponse(nudge=None)

    if outbound_nudge_sent_today(now=now):
        return OutboundNudgeResponse(nudge=None)

    variant = variant_for_segment(assignment, segment)
    chosen_in_app = choose_in_app_nudge(
        entries,
        now=now,
        segment_override=segment,
        allow_surprise_reward=variant == "surprise_reward",
    )
    outbound = build_outbound_nudge_from_in_app(chosen_in_app, now=now)
    outbound = apply_experiment_metadata_to_outbound(outbound, assignment, segment)
    compliant = apply_outbound_policy_guardrails(outbound)
    record_nudge_telemetry(
        {
            "timestamp": now.isoformat(),
            "channel": "outbound",
            "variant": variant,
            "holdout": False,
            "cohort_start": assignment["cohort_start"],
            "evaluation_window_end": assignment["evaluation_window_end"],
            "segment": segment,
            "nudge_id": compliant.id,
        }
    )
    record_outbound_nudge_delivery(now=now)
    return OutboundNudgeResponse(nudge=compliant)


@router.get("/nudges/telemetry/day7", response_model=Day7KpiResponse)
def get_day7_kpis() -> Day7KpiResponse:
    now = datetime.now(timezone.utc)
    entries = list_entries()
    assignment = get_experiment_assignment()
    telemetry = list_nudge_telemetry()
    rows = build_day7_kpi_rows(entries, assignment, telemetry)
    return Day7KpiResponse(generated_at=now, window_days=14, rows=rows)
