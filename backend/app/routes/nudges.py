"""Routes that expose Smart Nudge payloads."""

from fastapi import APIRouter

from ..models.nudge import InAppNudgeResponse
from ..services.nudges import (
    build_day_one_to_seven_habit_nudge,
    build_early_insight_nudge,
    build_in_app_nudge,
    classify_behavior_segment,
    get_habit_window_day,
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

    habit_day = get_habit_window_day(entries)
    if habit_day is not None:
        return InAppNudgeResponse(
            nudge=build_day_one_to_seven_habit_nudge(segment, day_number=habit_day)
        )

    return InAppNudgeResponse(nudge=build_in_app_nudge(segment))
