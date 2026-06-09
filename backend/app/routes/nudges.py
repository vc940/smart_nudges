"""Routes that expose Smart Nudge payloads."""

from fastapi import APIRouter

from ..models.nudge import InAppNudgeResponse
from ..services.nudges import (
    build_early_insight_nudge,
    build_in_app_nudge,
    classify_behavior_segment,
    qualifies_for_early_insight,
)
from ..storage import list_entries

router = APIRouter()


@router.get("/nudges/in-app", response_model=InAppNudgeResponse)
def get_in_app_nudge() -> InAppNudgeResponse:
    entries = list_entries()
    if not entries:
        return InAppNudgeResponse(nudge=None)

    segment = classify_behavior_segment(entries)
    if qualifies_for_early_insight(entries):
        return InAppNudgeResponse(nudge=build_early_insight_nudge(segment))

    return InAppNudgeResponse(nudge=build_in_app_nudge(segment))
