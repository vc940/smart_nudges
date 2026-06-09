"""Behavior segmentation and in-app nudge selection."""

from datetime import datetime, timedelta, timezone
from typing import Literal

from ..models.entry import Entry
from ..models.nudge import InAppNudge, NudgeCta, NudgePolicy, OutboundNudge

BehaviorSegment = Literal["engaged", "casual", "lapsing"]
_UNSAFE_FRAGMENTS = (
    "don't lose",
    "lose your",
    "missed",
    "fail",
    "failing",
    "too late",
    "should have",
    "behind",
)


def qualifies_for_early_insight(entries: list[Entry]) -> bool:
    if len(entries) < 3:
        return False

    unique_days = {entry.timestamp.date().isoformat() for entry in entries}
    return len(unique_days) >= 2


def get_habit_window_day(entries: list[Entry], now: datetime | None = None) -> int | None:
    if not entries:
        return None

    if now is None:
        now = datetime.now(timezone.utc)

    first_entry_timestamp = min(entry.timestamp for entry in entries)
    day_number = (now.date() - first_entry_timestamp.date()).days + 1
    if day_number < 1 or day_number > 7:
        return None
    return day_number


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


def build_early_insight_nudge(
    segment: BehaviorSegment, now: datetime | None = None
) -> InAppNudge:
    if now is None:
        now = datetime.now(timezone.utc)

    return InAppNudge(
        id="in-app-early-insight",
        channel="in_app",
        segment=segment,
        title="Early pattern spotted",
        message="You already have 3 check-ins across 2 days—nice momentum to build on.",
        cta=NudgeCta(label="See your trend", path="/insights"),
        generated_at=now,
    )


def build_day_one_to_seven_habit_nudge(
    segment: BehaviorSegment, day_number: int, now: datetime | None = None
) -> InAppNudge:
    if now is None:
        now = datetime.now(timezone.utc)

    day_titles = {
        1: "Day 1: Start your habit loop",
        2: "Day 2: Keep your streak gentle",
        3: "Day 3: Stay in rhythm",
        4: "Day 4: Halfway through week one",
        5: "Day 5: Keep your restart gentle",
        6: "Day 6: One small check-in helps",
        7: "Day 7: Finish week one strong",
    }
    day_prompts = {
        1: "A second quick log today makes tomorrow easier.",
        2: "A 60-second reflection keeps momentum alive.",
        3: "A quick check-in now protects your early consistency.",
        4: "You are building a repeatable routine one log at a time.",
        5: "A tiny check-in helps you close week one.",
        6: "Even one line today keeps your habit warm.",
        7: "Mark the end of week one with one final short entry.",
    }
    segment_lead = {
        "engaged": "You're showing up consistently.",
        "casual": "Small steps still count.",
        "lapsing": "Fresh starts count.",
    }
    cta_label = (
        "Log today's check-in" if day_number <= 3 else "Do a 60-second check-in"
    )

    return InAppNudge(
        id=f"in-app-habit-day-{day_number}-{segment}",
        channel="in_app",
        segment=segment,
        title=day_titles[day_number],
        message=f"{segment_lead[segment]} {day_prompts[day_number]}",
        cta=NudgeCta(label=cta_label, path="/log"),
        generated_at=now,
    )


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


def choose_in_app_nudge(entries: list[Entry], now: datetime | None = None) -> InAppNudge:
    if now is None:
        now = datetime.now(timezone.utc)

    segment = classify_behavior_segment(entries, now=now)
    if qualifies_for_early_insight(entries):
        return build_early_insight_nudge(segment, now=now)

    habit_day = get_habit_window_day(entries, now=now)
    if habit_day is not None:
        return build_day_one_to_seven_habit_nudge(segment, day_number=habit_day, now=now)

    return build_in_app_nudge(segment, now=now)


def _has_unsafe_framing(text: str) -> bool:
    lowered = text.lower()
    return any(fragment in lowered for fragment in _UNSAFE_FRAGMENTS)


def apply_in_app_policy_guardrails(nudge: InAppNudge) -> InAppNudge:
    if _has_unsafe_framing(f"{nudge.title} {nudge.message}"):
        return nudge.model_copy(
            update={
                "title": "Small reset, still on track",
                "message": "A gentle restart today is enough. One short check-in helps you reconnect.",
                "policy": NudgePolicy(framing="recovery", rewritten=True),
            }
        )

    return nudge.model_copy(
        update={"policy": NudgePolicy(framing="recovery", rewritten=False)}
    )


def build_outbound_nudge_from_in_app(
    in_app: InAppNudge, now: datetime | None = None
) -> OutboundNudge:
    if now is None:
        now = datetime.now(timezone.utc)

    outbound_id = in_app.id.replace("in-app", "outbound", 1)
    return OutboundNudge(
        id=outbound_id,
        channel="outbound",
        segment=in_app.segment,
        title=in_app.title,
        message=in_app.message,
        cta=in_app.cta,
        generated_at=now,
    )


def apply_outbound_policy_guardrails(nudge: OutboundNudge) -> OutboundNudge:
    if _has_unsafe_framing(f"{nudge.title} {nudge.message}"):
        return nudge.model_copy(
            update={
                "title": "Small reset, still on track",
                "message": "A gentle restart today is enough. One short check-in helps you reconnect.",
                "policy": NudgePolicy(framing="recovery", rewritten=True),
            }
        )

    return nudge.model_copy(
        update={"policy": NudgePolicy(framing="recovery", rewritten=False)}
    )
