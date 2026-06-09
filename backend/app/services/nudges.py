"""Behavior segmentation and in-app nudge selection."""

import random
from datetime import datetime, timedelta, timezone
from typing import Literal

from ..models.entry import Entry
from ..models.nudge import (
    Day7KpiRow,
    InAppNudge,
    NudgeCta,
    NudgeExperiment,
    NudgePolicy,
    OutboundNudge,
)

BehaviorSegment = Literal["engaged", "casual", "lapsing"]
ExperimentVariant = Literal["control", "surprise_reward"]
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
_DEPTH_GUARDRAIL = 0.4  # target at least 40% weekly rich entries
_SURPRISE_REWARD_RATE = 0.20  # 20% variable reinforcement rate
_SURPRISE_REWARD_MIN_ENTRIES = 2  # minimum entries required to fire surprise reward
_HOLDOUT_RATE = 0.2
_EVALUATION_WINDOW_DAYS = 14
_SEGMENTS: tuple[BehaviorSegment, ...] = ("engaged", "casual", "lapsing")
_EXPERIMENT_VARIANTS: tuple[ExperimentVariant, ...] = ("control", "surprise_reward")
_NON_HOLDOUT_VARIANTS: tuple[ExperimentVariant, ...] = ("control", "surprise_reward")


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


def is_rich_entry(entry: Entry) -> bool:
    """An entry is 'rich' if it has a non-empty note or at least one tag."""
    return bool(entry.note and entry.note.strip()) or len(entry.tags) > 0


def calculate_rich_entry_ratio(entries: list[Entry], now: datetime | None = None) -> float:
    """Calculate ratio of rich entries in the past 7 days. Returns 0.0 if no recent entries."""
    if now is None:
        now = datetime.now(timezone.utc)

    window_start = now - timedelta(days=7)
    recent_entries = [e for e in entries if e.timestamp >= window_start]

    if not recent_entries:
        return 0.0

    rich_count = sum(1 for e in recent_entries if is_rich_entry(e))
    return rich_count / len(recent_entries)


def is_below_depth_guardrail(entries: list[Entry], now: datetime | None = None) -> bool:
    """True when weekly rich-entry ratio drops below the 40% target.

    Returns False when there are no entries in the past 7 days — an absence of recent
    data is not the same as poor-quality data and should not trigger depth prompts.
    """
    if not entries:
        return False
    if now is None:
        now = datetime.now(timezone.utc)
    window_start = now - timedelta(days=7)
    recent_entries = [e for e in entries if e.timestamp >= window_start]
    if not recent_entries:
        return False
    rich_count = sum(1 for e in recent_entries if is_rich_entry(e))
    ratio = rich_count / len(recent_entries)
    return ratio < _DEPTH_GUARDRAIL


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


def build_depth_protection_nudge(
    segment: BehaviorSegment, now: datetime | None = None
) -> InAppNudge:
    """Build a nudge that encourages richer entries when depth guardrail is breached."""
    if now is None:
        now = datetime.now(timezone.utc)

    messages: dict[str, str] = {
        "engaged": "Add a little context today — your patterns get sharper when you include a note or tag.",
        "casual": "Even a short note transforms a check-in into a useful insight.",
        "lapsing": "One check-in with a note gives you richer feedback to build on.",
    }

    return InAppNudge(
        id=f"in-app-depth-prompt-{segment}",
        channel="in_app",
        segment=segment,
        title="Richer entries unlock better insights",
        message=messages[segment],
        cta=NudgeCta(label="Add a note to your next check-in", path="/log"),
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


def should_fire_surprise_reward(
    entries: list[Entry],
    now: datetime | None = None,
    rand_val: float | None = None,
) -> bool:
    """Return True when a variable surprise insight reward should fire during Day 1–7.

    Conditions (all must hold):
    - At least 2 entries exist (minimum data threshold for any insight).
    - User is inside the Day 1–7 habit window.
    - Probabilistic gate fires (~20% of the time).
    """
    if len(entries) < _SURPRISE_REWARD_MIN_ENTRIES:
        return False
    if get_habit_window_day(entries, now=now) is None:
        return False
    actual_rand = rand_val if rand_val is not None else random.random()
    return actual_rand < _SURPRISE_REWARD_RATE


def build_surprise_insight_nudge(
    segment: BehaviorSegment, now: datetime | None = None
) -> InAppNudge:
    """Build an occasional surprise insight reward nudge shown during Day 1–7."""
    if now is None:
        now = datetime.now(timezone.utc)

    messages: dict[str, str] = {
        "engaged": "You're logging consistently — an early pattern is already emerging across your check-ins.",
        "casual": "Even a few check-ins are enough to spot an early trend. Keep going!",
        "lapsing": "You came back — that counts. A couple more logs will reveal your first real pattern.",
    }

    return InAppNudge(
        id="in-app-surprise-insight",
        channel="in_app",
        segment=segment,
        title="Surprise: an early insight just unlocked",
        message=messages[segment],
        cta=NudgeCta(label="See your trend", path="/insights"),
        generated_at=now,
    )


def choose_in_app_nudge(
    entries: list[Entry],
    now: datetime | None = None,
    surprise_rand_val: float | None = None,
    segment_override: BehaviorSegment | None = None,
    allow_surprise_reward: bool = True,
) -> InAppNudge:
    if now is None:
        now = datetime.now(timezone.utc)

    segment = segment_override or classify_behavior_segment(entries, now=now)
    if qualifies_for_early_insight(entries):
        return build_early_insight_nudge(segment, now=now)

    habit_day = get_habit_window_day(entries, now=now)
    if habit_day is not None:
        if allow_surprise_reward and should_fire_surprise_reward(
            entries, now=now, rand_val=surprise_rand_val
        ):
            return build_surprise_insight_nudge(segment, now=now)
        return build_day_one_to_seven_habit_nudge(segment, day_number=habit_day, now=now)

    if is_below_depth_guardrail(entries, now=now):
        return build_depth_protection_nudge(segment, now=now)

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


def build_experiment_assignment(
    entries: list[Entry], now: datetime | None = None
) -> dict:
    if now is None:
        now = datetime.now(timezone.utc)

    cohort_start_date = min(entry.timestamp.date() for entry in entries)
    evaluation_window_end = cohort_start_date + timedelta(days=_EVALUATION_WINDOW_DAYS - 1)
    holdout = random.random() < _HOLDOUT_RATE

    variants: dict[BehaviorSegment, ExperimentVariant] = {}
    for segment in _SEGMENTS:
        variants[segment] = random.choice(_EXPERIMENT_VARIANTS)

    return {
        "cohort_start": cohort_start_date.isoformat(),
        "evaluation_window_end": evaluation_window_end.isoformat(),
        "holdout": holdout,
        "variants": variants,
        "assigned_at": now.isoformat(),
    }


def build_nudge_experiment_metadata(
    assignment: dict, segment: BehaviorSegment
) -> NudgeExperiment:
    if assignment["holdout"]:
        return NudgeExperiment(
            holdout=True,
            variant="holdout",
            cohort_start=assignment["cohort_start"],
            evaluation_window_end=assignment["evaluation_window_end"],
        )
    return NudgeExperiment(
        holdout=False,
        variant=assignment["variants"][segment],
        cohort_start=assignment["cohort_start"],
        evaluation_window_end=assignment["evaluation_window_end"],
    )


def apply_experiment_metadata_to_in_app(
    nudge: InAppNudge, assignment: dict, segment: BehaviorSegment
) -> InAppNudge:
    return nudge.model_copy(
        update={"experiment": build_nudge_experiment_metadata(assignment, segment)}
    )


def apply_experiment_metadata_to_outbound(
    nudge: OutboundNudge, assignment: dict, segment: BehaviorSegment
) -> OutboundNudge:
    return nudge.model_copy(
        update={"experiment": build_nudge_experiment_metadata(assignment, segment)}
    )


def variant_for_segment(assignment: dict, segment: BehaviorSegment) -> ExperimentVariant:
    variant = assignment["variants"][segment]
    if variant == "surprise_reward":
        return "surprise_reward"
    return "control"


def build_day7_kpi_rows(
    entries: list[Entry],
    assignment: dict | None,
    telemetry_events: list[dict],
) -> list[Day7KpiRow]:
    if assignment is None:
        return []

    cohort_start = datetime.fromisoformat(assignment["cohort_start"]).date()
    day7_date = cohort_start + timedelta(days=6)
    retained_on_day7 = any(entry.timestamp.date() == day7_date for entry in entries)

    counts: dict[str, dict[str, int]] = {
        "control": {"in_app": 0, "outbound": 0},
        "surprise_reward": {"in_app": 0, "outbound": 0},
        "holdout": {"in_app": 0, "outbound": 0},
    }
    saw_holdout = False

    for event in telemetry_events:
        if event.get("cohort_start") != assignment["cohort_start"]:
            continue
        channel = event.get("channel")
        variant = event.get("variant")
        if variant not in counts:
            continue
        if channel in ("in_app", "outbound"):
            counts[variant][channel] += 1
        if event.get("holdout") is True:
            saw_holdout = True

    rows: list[Day7KpiRow] = []
    if assignment["holdout"] or saw_holdout:
        rows.append(
            Day7KpiRow(
                cohort_start=assignment["cohort_start"],
                evaluation_window_end=assignment["evaluation_window_end"],
                variant="holdout",
                users=1,
                day7_retained_users=1 if retained_on_day7 else 0,
                day7_retention_rate=1.0 if retained_on_day7 else 0.0,
                in_app_nudges=0,
                outbound_nudges=0,
            )
        )
        return rows

    for variant in _NON_HOLDOUT_VARIANTS:
        if counts[variant]["in_app"] == 0 and counts[variant]["outbound"] == 0:
            continue
        rows.append(
            Day7KpiRow(
                cohort_start=assignment["cohort_start"],
                evaluation_window_end=assignment["evaluation_window_end"],
                variant=variant,
                users=1,
                day7_retained_users=1 if retained_on_day7 else 0,
                day7_retention_rate=1.0 if retained_on_day7 else 0.0,
                in_app_nudges=counts[variant]["in_app"],
                outbound_nudges=counts[variant]["outbound"],
            )
        )

    if not rows:
        rows.append(
            Day7KpiRow(
                cohort_start=assignment["cohort_start"],
                evaluation_window_end=assignment["evaluation_window_end"],
                variant=variant_for_segment(assignment, "casual"),
                users=1,
                day7_retained_users=1 if retained_on_day7 else 0,
                day7_retention_rate=1.0 if retained_on_day7 else 0.0,
                in_app_nudges=0,
                outbound_nudges=0,
            )
        )
    return rows
