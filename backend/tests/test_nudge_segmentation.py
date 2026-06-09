"""Tests for lifecycle behavior segmentation."""

from datetime import datetime, timedelta, timezone

from app.models.entry import Entry
from app.services.nudges import classify_behavior_segment


def _entry_at(ts: datetime) -> Entry:
    return Entry(id=f"entry-{ts.isoformat()}", mood=3, energy=5, note=None, tags=[], timestamp=ts)


def test_classifies_lapsing_when_latest_entry_is_3plus_days_old():
    now = datetime(2026, 6, 10, 12, 0, tzinfo=timezone.utc)
    entries = [
        _entry_at(now - timedelta(days=6)),
        _entry_at(now - timedelta(days=3, minutes=1)),
    ]

    assert classify_behavior_segment(entries, now=now) == "lapsing"


def test_classifies_casual_for_recent_but_low_frequency_activity():
    now = datetime(2026, 6, 10, 12, 0, tzinfo=timezone.utc)
    entries = [
        _entry_at(now - timedelta(days=1)),
        _entry_at(now - timedelta(days=5)),
    ]

    assert classify_behavior_segment(entries, now=now) == "casual"

