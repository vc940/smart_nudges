"""Behavior segmentation and in-app nudge selection."""

from datetime import datetime, timedelta, timezone
from typing import Literal

from ..models.entry import Entry
from ..models.nudge import InAppNudge, NudgeCta

BehaviorSegment = Literal["engaged", "casual", "lapsing"]


def classify_behavior_segment(
    entries: list[Entry], now: datetime | None = None
) -> BehaviorSegment:
    if now is None:
        now = datetime.now(timezone.utc)

    most_recent = max(entry.timestamp for entry in entries)
    if now - most_recent >= timedelta(days=3):
        return "lapsing"

    recent_window_start = now - timedelta(days=7)
    recent_entry_count = sum(1 for entry in entries if entry.timestamp >= recent_window_start)
    if recent_entry_count >= 3:
        return "engaged"

    return "casual"


def build_in_app_nudge(segment: BehaviorSegment, now: datetime | None = None) -> InAppNudge:
    if now is None:
        now = datetime.now(timezone.utc)

    if segment == "lapsing":
        return InAppNudge(
            id="in-app-lapsing-restart",
            channel="in_app",
            segment=segment,
            title="Welcome back, no pressure",
            message="Even one line is a win today.",
            cta=NudgeCta(label="Start a quick check-in", path="/log"),
            generated_at=now,
        )

    if segment == "casual":
        return InAppNudge(
            id="in-app-casual-consistency",
            channel="in_app",
            segment=segment,
            title="Keep your rhythm warm",
            message="A 60-second check-in today makes tomorrow easier.",
            cta=NudgeCta(label="Log again", path="/log"),
            generated_at=now,
        )

    return InAppNudge(
        id="in-app-checkin-reframe",
        channel="in_app",
        segment=segment,
        title="Quick reset",
        message="One small reflection can shift your next hour.",
        cta=NudgeCta(label="Log again", path="/log"),
        generated_at=now,
    )

