"""Routes that expose Smart Nudge payloads."""

from datetime import datetime, timezone

from fastapi import APIRouter

from ..models.nudge import InAppNudge, InAppNudgeResponse, NudgeCta
from ..storage import list_entries

router = APIRouter()


@router.get("/nudges/in-app", response_model=InAppNudgeResponse)
def get_in_app_nudge() -> InAppNudgeResponse:
    entries = list_entries()
    if not entries:
        return InAppNudgeResponse(nudge=None)

    return InAppNudgeResponse(
        nudge=InAppNudge(
            id="in-app-checkin-reframe",
            channel="in_app",
            title="Quick reset",
            message="One small reflection can shift your next hour.",
            cta=NudgeCta(label="Log again", path="/log"),
            generated_at=datetime.now(timezone.utc),
        )
    )
