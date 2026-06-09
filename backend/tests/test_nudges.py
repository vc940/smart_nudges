"""Tests for smart nudge contract endpoint."""

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import storage
from app.models.entry import Entry
from app.models.nudge import InAppNudge, NudgeCta
from app.services.nudges import (
    apply_in_app_policy_guardrails,
    calculate_rich_entry_ratio,
    choose_in_app_nudge,
    classify_behavior_segment,
    is_below_depth_guardrail,
    should_fire_surprise_reward,
)

class TestInAppNudge:
    def test_returns_empty_nudge_when_user_has_no_entries(self, client: TestClient):
        resp = client.get("/api/nudges/in-app")
        assert resp.status_code == 200
        assert resp.json() == {"nudge": None}

    def test_returns_casual_nudge_for_recent_light_activity(self, client: TestClient):
        first_resp = client.post(
            "/api/entries",
            json={"mood": 2, "energy": 3, "note": "A rough afternoon", "tags": ["stress"]},
        )
        second_resp = client.post(
            "/api/entries",
            json={"mood": 3, "energy": 5, "note": "A second check-in", "tags": ["stress"]},
        )

        first_id = first_resp.json()["id"]
        second_id = second_resp.json()["id"]
        raw = storage._read_all()
        now = datetime.now(timezone.utc)
        for entry in raw:
            if entry["id"] == first_id:
                entry["timestamp"] = (now - timedelta(days=8, hours=1)).isoformat()
            if entry["id"] == second_id:
                entry["timestamp"] = (now - timedelta(days=1)).isoformat()
        storage._write_all(raw)

        resp = client.get("/api/nudges/in-app")
        assert resp.status_code == 200
        payload = resp.json()
        assert payload["nudge"] is not None

        nudge = payload["nudge"]
        assert nudge["id"] == "in-app-casual-consistency"
        assert nudge["channel"] == "in_app"
        assert nudge["segment"] == "casual"
        assert nudge["title"] == "Keep your rhythm warm"
        assert "A 60-second check-in today makes tomorrow easier." in nudge["message"]
        assert nudge["cta"] == {
            "label": "Log again",
            "path": "/log",
        }
        # Stable, ISO-8601 UTC timestamp contract
        datetime.fromisoformat(nudge["generated_at"].replace("Z", "+00:00")).astimezone(
            timezone.utc
        )

    def test_returns_lapsing_nudge_when_last_entry_is_stale(self, client: TestClient):
        create_resp = client.post(
            "/api/entries",
            json={"mood": 3, "energy": 4, "note": "Been a while", "tags": ["stress"]},
        )
        stale_id = create_resp.json()["id"]

        raw = storage._read_all()
        stale_timestamp = datetime.now(timezone.utc) - timedelta(days=10)
        for entry in raw:
            if entry["id"] == stale_id:
                entry["timestamp"] = stale_timestamp.isoformat()
        storage._write_all(raw)

        resp = client.get("/api/nudges/in-app")
        assert resp.status_code == 200
        nudge = resp.json()["nudge"]
        assert nudge is not None
        assert nudge["id"] == "in-app-lapsing-restart"
        assert nudge["segment"] == "lapsing"
        assert nudge["title"] == "Welcome back, no pressure"
        assert "Even one line is a win today." in nudge["message"]

    def test_returns_safe_fallback_when_three_logs_are_same_day(self, client: TestClient):
        created_ids: list[str] = []
        for i in range(3):
            create_resp = client.post(
                "/api/entries",
                json={
                    "mood": 3,
                    "energy": 4,
                    "note": f"same-day-{i}",
                    "tags": ["stress"],
                },
            )
            created_ids.append(create_resp.json()["id"])

        raw = storage._read_all()
        now = datetime.now(timezone.utc)
        same_day_times = [
            now - timedelta(hours=1),
            now - timedelta(hours=2),
            now - timedelta(hours=3),
        ]
        for idx, entry_id in enumerate(created_ids):
            for entry in raw:
                if entry["id"] == entry_id:
                    entry["timestamp"] = same_day_times[idx].isoformat()
                    break
        storage._write_all(raw)

        # Pin random above the surprise-reward rate so fixed habit nudge always fires.
        with patch("app.services.nudges.random.random", return_value=0.5):
            resp = client.get("/api/nudges/in-app")
        assert resp.status_code == 200
        nudge = resp.json()["nudge"]
        assert nudge is not None
        assert nudge["id"] == "in-app-habit-day-1-engaged"
        assert "insight" not in nudge["message"].lower()

    def test_returns_early_insight_only_after_three_logs_across_two_days(
        self, client: TestClient
    ):
        created_ids: list[str] = []
        for i in range(3):
            create_resp = client.post(
                "/api/entries",
                json={
                    "mood": 4,
                    "energy": 6,
                    "note": f"threshold-{i}",
                    "tags": ["deep-work"],
                },
            )
            created_ids.append(create_resp.json()["id"])

        raw = storage._read_all()
        now = datetime.now(timezone.utc)
        threshold_times = [
            now - timedelta(hours=3),
            now - timedelta(days=1, hours=2),
            now - timedelta(days=1, hours=5),
        ]
        for idx, entry_id in enumerate(created_ids):
            for entry in raw:
                if entry["id"] == entry_id:
                    entry["timestamp"] = threshold_times[idx].isoformat()
                    break
        storage._write_all(raw)

        resp = client.get("/api/nudges/in-app")
        assert resp.status_code == 200
        nudge = resp.json()["nudge"]
        assert nudge is not None
        assert nudge["id"] == "in-app-early-insight"
        assert nudge["segment"] == "engaged"
        assert "3 check-ins across 2 days" in nudge["message"]

    def test_returns_day_one_habit_nudge_for_new_user_below_insight_threshold(
        self, client: TestClient
    ):
        client.post(
            "/api/entries",
            json={"mood": 4, "energy": 5, "note": "first check-in", "tags": ["stress"]},
        )

        resp = client.get("/api/nudges/in-app")
        assert resp.status_code == 200
        nudge = resp.json()["nudge"]
        assert nudge is not None
        assert nudge["id"] == "in-app-habit-day-1-casual"
        assert nudge["segment"] == "casual"
        assert "Day 1" in nudge["title"]

    def test_returns_day_five_habit_nudge_for_lapsing_first_week_user(
        self, client: TestClient
    ):
        create_resp = client.post(
            "/api/entries",
            json={"mood": 3, "energy": 4, "note": "starting point", "tags": ["stress"]},
        )
        entry_id = create_resp.json()["id"]

        raw = storage._read_all()
        day_five = datetime.now(timezone.utc) - timedelta(days=4, hours=2)
        for entry in raw:
            if entry["id"] == entry_id:
                entry["timestamp"] = day_five.isoformat()
        storage._write_all(raw)

        resp = client.get("/api/nudges/in-app")
        assert resp.status_code == 200
        nudge = resp.json()["nudge"]
        assert nudge is not None
        assert nudge["id"] == "in-app-habit-day-5-lapsing"
        assert nudge["segment"] == "lapsing"
        assert "Day 5" in nudge["title"]

    def test_returns_non_habit_nudge_after_day_seven_window(self, client: TestClient):
        create_resp = client.post(
            "/api/entries",
            json={"mood": 3, "energy": 4, "note": "older user", "tags": ["stress"]},
        )
        entry_id = create_resp.json()["id"]

        raw = storage._read_all()
        day_eight = datetime.now(timezone.utc) - timedelta(days=7, hours=1)
        for entry in raw:
            if entry["id"] == entry_id:
                entry["timestamp"] = day_eight.isoformat()
        storage._write_all(raw)

        resp = client.get("/api/nudges/in-app")
        assert resp.status_code == 200
        nudge = resp.json()["nudge"]
        assert nudge is not None
        assert nudge["id"] == "in-app-lapsing-restart"

    def test_rewrites_guilt_framed_in_app_copy_before_delivery(self):
        unsafe = InAppNudge(
            id="unsafe-test",
            channel="in_app",
            segment="casual",
            title="Don't lose your streak",
            message="You missed two days already; don't fail again.",
            cta=NudgeCta(label="Fix it now", path="/log"),
            generated_at=datetime.now(timezone.utc),
        )

        safe = apply_in_app_policy_guardrails(unsafe)
        assert safe.policy is not None
        assert safe.policy.framing == "recovery"
        assert safe.policy.rewritten is True
        assert "lose" not in safe.title.lower()
        assert "fail" not in safe.message.lower()
        assert "missed" not in safe.message.lower()

    def test_persists_experiment_assignment_across_sessions(self, client: TestClient):
        storage.save_experiment_assignment({})
        client.post("/api/entries", json={"mood": 3, "energy": 5, "note": "", "tags": []})

        with patch(
            "app.services.nudges.random.random",
            side_effect=[0.9, 0.2, 0.8, 0.8],
        ):
            first = client.get("/api/nudges/in-app")

        assert first.status_code == 200
        first_nudge = first.json()["nudge"]
        assert first_nudge is not None
        assert first_nudge["experiment"]["holdout"] is False
        first_variant = first_nudge["experiment"]["variant"]

        with patch(
            "app.services.nudges.random.random",
            side_effect=[0.1, 0.9, 0.9, 0.9],
        ):
            second = client.get("/api/nudges/in-app")

        assert second.status_code == 200
        second_nudge = second.json()["nudge"]
        assert second_nudge is not None
        assert second_nudge["experiment"]["variant"] == first_variant
        assert second_nudge["experiment"]["holdout"] is False

    def test_persistent_holdout_suppresses_nudges(self, client: TestClient):
        storage.save_experiment_assignment({})
        client.post("/api/entries", json={"mood": 3, "energy": 5, "note": "", "tags": []})

        with patch("app.services.nudges.random.random", return_value=0.0):
            first = client.get("/api/nudges/in-app")
        assert first.status_code == 200
        assert first.json() == {"nudge": None}

        with patch("app.services.nudges.random.random", return_value=0.9):
            second = client.get("/api/nudges/in-app")
            outbound = client.get("/api/nudges/outbound")

        assert second.status_code == 200
        assert second.json() == {"nudge": None}
        assert outbound.status_code == 200
        assert outbound.json() == {"nudge": None}


class TestOutboundNudge:
    def test_returns_null_outbound_nudge_when_user_has_no_entries(self, client: TestClient):
        resp = client.get("/api/nudges/outbound")
        assert resp.status_code == 200
        assert resp.json() == {"nudge": None}

    def test_limits_outbound_nudges_to_one_per_day(self, client: TestClient):
        client.post(
            "/api/entries",
            json={"mood": 4, "energy": 6, "note": "a check-in", "tags": ["deep-work"]},
        )

        first = client.get("/api/nudges/outbound")
        assert first.status_code == 200
        first_nudge = first.json()["nudge"]
        assert first_nudge is not None
        assert first_nudge["channel"] == "outbound"
        assert first_nudge["policy"]["framing"] == "recovery"

        second = client.get("/api/nudges/outbound")
        assert second.status_code == 200
        assert second.json() == {"nudge": None}

    def test_day7_kpi_telemetry_endpoint_groups_by_variant(self, client: TestClient):
        storage.save_experiment_assignment({})
        first = client.post("/api/entries", json={"mood": 3, "energy": 5, "note": "", "tags": []})
        second = client.post(
            "/api/entries",
            json={"mood": 4, "energy": 6, "note": "day7 retained", "tags": ["deep-work"]},
        )
        first_id = first.json()["id"]
        second_id = second.json()["id"]

        now = datetime.now(timezone.utc)
        raw = storage._read_all()
        for entry in raw:
            if entry["id"] == first_id:
                entry["timestamp"] = (now - timedelta(days=6, hours=1)).isoformat()
            if entry["id"] == second_id:
                entry["timestamp"] = (now - timedelta(hours=2)).isoformat()
        storage._write_all(raw)

        with patch(
            "app.services.nudges.random.random",
            side_effect=[0.9, 0.9, 0.9, 0.9, 0.9, 0.9],
        ):
            in_app = client.get("/api/nudges/in-app")
            outbound = client.get("/api/nudges/outbound")

        assert in_app.status_code == 200
        assert in_app.json()["nudge"] is not None
        assert outbound.status_code == 200

        telemetry = client.get("/api/nudges/telemetry/day7")
        assert telemetry.status_code == 200
        payload = telemetry.json()
        assert payload["window_days"] == 14
        assert len(payload["rows"]) >= 1

        matching_rows = [r for r in payload["rows"] if r["variant"] != "holdout"]
        assert matching_rows
        row = matching_rows[0]
        assert row["cohort_start"] == (now - timedelta(days=6)).date().isoformat()
        assert row["users"] >= 1
        assert row["day7_retained_users"] in (0, 1)
        assert 0 <= row["day7_retention_rate"] <= 1


def _make_entry(
    entry_id: str,
    timestamp: datetime,
    note: str | None = None,
    tags: list[str] | None = None,
) -> Entry:
    return Entry(
        id=entry_id,
        mood=3,
        energy=5,
        note=note,
        tags=tags or [],
        timestamp=timestamp,
    )


class TestDepthProtection:
    def test_rich_entry_ratio_is_zero_when_all_quick_check_ins(self):
        now = datetime.now(timezone.utc)
        entries = [
            _make_entry("e1", now - timedelta(hours=1), note=None, tags=[]),
            _make_entry("e2", now - timedelta(hours=2), note=None, tags=[]),
            _make_entry("e3", now - timedelta(hours=3), note=None, tags=[]),
        ]
        assert calculate_rich_entry_ratio(entries, now=now) == 0.0

    def test_rich_entry_ratio_is_one_when_all_entries_have_notes(self):
        now = datetime.now(timezone.utc)
        entries = [
            _make_entry("e1", now - timedelta(hours=1), note="good day"),
            _make_entry("e2", now - timedelta(hours=2), note="another note"),
        ]
        assert calculate_rich_entry_ratio(entries, now=now) == 1.0

    def test_rich_entry_ratio_is_one_when_all_entries_have_tags(self):
        now = datetime.now(timezone.utc)
        entries = [
            _make_entry("e1", now - timedelta(hours=1), tags=["exercise"]),
            _make_entry("e2", now - timedelta(hours=2), tags=["sleep", "stress"]),
        ]
        assert calculate_rich_entry_ratio(entries, now=now) == 1.0

    def test_rich_entry_ratio_is_correct_for_mixed_entries(self):
        now = datetime.now(timezone.utc)
        entries = [
            _make_entry("e1", now - timedelta(hours=1), note="deep reflection"),
            _make_entry("e2", now - timedelta(hours=2), note=None, tags=[]),
            _make_entry("e3", now - timedelta(hours=3), note=None, tags=[]),
            _make_entry("e4", now - timedelta(hours=4), note=None, tags=[]),
        ]
        assert calculate_rich_entry_ratio(entries, now=now) == 0.25

    def test_rich_entry_ratio_ignores_entries_older_than_seven_days(self):
        now = datetime.now(timezone.utc)
        entries = [
            _make_entry("e1", now - timedelta(days=8), note="old rich entry"),
            _make_entry("e2", now - timedelta(hours=1), note=None, tags=[]),
        ]
        assert calculate_rich_entry_ratio(entries, now=now) == 0.0

    def test_is_below_depth_guardrail_true_when_ratio_below_40pct(self):
        now = datetime.now(timezone.utc)
        entries = [
            _make_entry("e1", now - timedelta(hours=1), note="rich"),
            _make_entry("e2", now - timedelta(hours=2), note=None, tags=[]),
            _make_entry("e3", now - timedelta(hours=3), note=None, tags=[]),
            _make_entry("e4", now - timedelta(hours=4), note=None, tags=[]),
            _make_entry("e5", now - timedelta(hours=5), note=None, tags=[]),
        ]
        assert is_below_depth_guardrail(entries, now=now) is True

    def test_is_below_depth_guardrail_false_when_ratio_at_or_above_40pct(self):
        now = datetime.now(timezone.utc)
        entries = [
            _make_entry("e1", now - timedelta(hours=1), note="rich"),
            _make_entry("e2", now - timedelta(hours=2), note="also rich"),
            _make_entry("e3", now - timedelta(hours=3), note=None, tags=[]),
            _make_entry("e4", now - timedelta(hours=4), note=None, tags=[]),
            _make_entry("e5", now - timedelta(hours=5), note=None, tags=[]),
        ]
        assert is_below_depth_guardrail(entries, now=now) is False

    def test_returns_depth_protection_nudge_when_depth_below_guardrail(
        self, client: TestClient
    ):
        # Establish user outside habit window (first entry > 7 days ago)
        old_resp = client.post(
            "/api/entries",
            json={"mood": 3, "energy": 5, "note": "", "tags": []},
        )
        old_id = old_resp.json()["id"]

        # Recent quick check-in within 7 days (no note, no tags) — only 2 entries
        # total so early insight threshold (3 across 2 days) is not reached
        recent_resp = client.post(
            "/api/entries",
            json={"mood": 3, "energy": 5, "note": "", "tags": []},
        )
        recent_id = recent_resp.json()["id"]

        now = datetime.now(timezone.utc)
        raw = storage._read_all()
        for entry in raw:
            if entry["id"] == old_id:
                entry["timestamp"] = (now - timedelta(days=10)).isoformat()
            elif entry["id"] == recent_id:
                entry["timestamp"] = (now - timedelta(hours=2)).isoformat()
        storage._write_all(raw)

        resp = client.get("/api/nudges/in-app")
        assert resp.status_code == 200
        nudge = resp.json()["nudge"]
        assert nudge is not None
        assert nudge["id"].startswith("in-app-depth-prompt-")
        assert "note" in nudge["message"].lower() or "tag" in nudge["message"].lower()

    def test_depth_protection_not_triggered_inside_habit_day_window(
        self, client: TestClient
    ):
        resp = client.post(
            "/api/entries",
            json={"mood": 3, "energy": 5, "note": "", "tags": []},
        )
        entry_id = resp.json()["id"]

        raw = storage._read_all()
        for entry in raw:
            if entry["id"] == entry_id:
                entry["timestamp"] = (
                    datetime.now(timezone.utc) - timedelta(days=2, hours=1)
                ).isoformat()
        storage._write_all(raw)

        resp = client.get("/api/nudges/in-app")
        assert resp.status_code == 200
        nudge = resp.json()["nudge"]
        assert nudge is not None
        assert nudge["id"].startswith("in-app-habit-day-")

    def test_depth_protection_not_triggered_when_early_insight_qualifies(
        self, client: TestClient
    ):
        created_ids: list[str] = []
        for i in range(3):
            resp = client.post(
                "/api/entries",
                json={"mood": 4, "energy": 6, "note": "", "tags": []},
            )
            created_ids.append(resp.json()["id"])

        now = datetime.now(timezone.utc)
        raw = storage._read_all()
        timestamps = [
            now - timedelta(hours=1),
            now - timedelta(days=1, hours=2),
            now - timedelta(days=1, hours=5),
        ]
        for idx, entry_id in enumerate(created_ids):
            for entry in raw:
                if entry["id"] == entry_id:
                    entry["timestamp"] = timestamps[idx].isoformat()
                    break
        storage._write_all(raw)

        resp = client.get("/api/nudges/in-app")
        assert resp.status_code == 200
        nudge = resp.json()["nudge"]
        assert nudge is not None
        assert nudge["id"] == "in-app-early-insight"


class TestSurpriseInsightReward:
    def test_should_not_fire_when_below_min_entry_threshold(self):
        now = datetime.now(timezone.utc)
        entries = [_make_entry("e1", now - timedelta(hours=1))]
        assert should_fire_surprise_reward(entries, now=now, rand_val=0.1) is False

    def test_should_not_fire_outside_habit_window(self):
        now = datetime.now(timezone.utc)
        entries = [
            _make_entry("e1", now - timedelta(days=10)),
            _make_entry("e2", now - timedelta(days=1)),
        ]
        assert should_fire_surprise_reward(entries, now=now, rand_val=0.1) is False

    def test_should_fire_when_eligible_and_rand_below_rate(self):
        now = datetime.now(timezone.utc)
        entries = [
            _make_entry("e1", now - timedelta(hours=1)),
            _make_entry("e2", now - timedelta(hours=2)),
        ]
        assert should_fire_surprise_reward(entries, now=now, rand_val=0.1) is True

    def test_should_not_fire_when_rand_at_or_above_rate(self):
        now = datetime.now(timezone.utc)
        entries = [
            _make_entry("e1", now - timedelta(hours=1)),
            _make_entry("e2", now - timedelta(hours=2)),
        ]
        assert should_fire_surprise_reward(entries, now=now, rand_val=0.5) is False

    def test_choose_returns_surprise_insight_in_habit_window_when_rand_fires(self):
        now = datetime.now(timezone.utc)
        entries = [
            _make_entry("e1", now - timedelta(hours=1)),
            _make_entry("e2", now - timedelta(hours=2)),
        ]
        nudge = choose_in_app_nudge(entries, now=now, surprise_rand_val=0.1)
        assert nudge.id == "in-app-surprise-insight"
        assert nudge.title == "Surprise: an early insight just unlocked"
        assert nudge.cta.path == "/insights"

    def test_choose_returns_habit_nudge_when_surprise_does_not_fire(self):
        now = datetime.now(timezone.utc)
        entries = [
            _make_entry("e1", now - timedelta(hours=1)),
            _make_entry("e2", now - timedelta(hours=2)),
        ]
        nudge = choose_in_app_nudge(entries, now=now, surprise_rand_val=0.5)
        assert nudge.id.startswith("in-app-habit-day-")

    def test_early_insight_takes_priority_over_surprise_reward(self):
        """Early insight fires first when user qualifies; surprise reward never competes."""
        now = datetime.now(timezone.utc)
        entries = [
            _make_entry("e1", now - timedelta(hours=1)),
            _make_entry("e2", now - timedelta(days=1, hours=2)),
            _make_entry("e3", now - timedelta(days=1, hours=5)),
        ]
        # qualifies_for_early_insight = True (3 entries across 2 days) — takes priority
        nudge = choose_in_app_nudge(entries, now=now, surprise_rand_val=0.1)
        assert nudge.id == "in-app-early-insight"

    def test_surprise_nudge_uses_segment_specific_copy(self):
        now = datetime.now(timezone.utc)
        engaged_entries = [
            _make_entry("e1", now - timedelta(hours=1)),
            _make_entry("e2", now - timedelta(hours=2)),
            _make_entry("e3", now - timedelta(hours=3)),
        ]
        nudge = choose_in_app_nudge(engaged_entries, now=now, surprise_rand_val=0.1)
        assert nudge.id == "in-app-surprise-insight"
        assert nudge.segment == classify_behavior_segment(engaged_entries, now=now)

    def test_http_endpoint_returns_surprise_nudge_when_rand_fires(self, client: TestClient):
        client.post("/api/entries", json={"mood": 3, "energy": 5, "note": "", "tags": []})
        client.post("/api/entries", json={"mood": 4, "energy": 6, "note": "", "tags": []})

        with patch("app.services.nudges.random.random", return_value=0.1):
            resp = client.get("/api/nudges/in-app")

        assert resp.status_code == 200
        nudge = resp.json()["nudge"]
        assert nudge is not None
        assert nudge["id"] == "in-app-surprise-insight"
        assert nudge["title"] == "Surprise: an early insight just unlocked"
        assert nudge["cta"]["path"] == "/insights"

    def test_http_endpoint_returns_habit_nudge_when_surprise_does_not_fire(
        self, client: TestClient
    ):
        client.post("/api/entries", json={"mood": 3, "energy": 5, "note": "", "tags": []})
        client.post("/api/entries", json={"mood": 4, "energy": 6, "note": "", "tags": []})

        with patch("app.services.nudges.random.random", return_value=0.5):
            resp = client.get("/api/nudges/in-app")

        assert resp.status_code == 200
        nudge = resp.json()["nudge"]
        assert nudge is not None
        assert nudge["id"].startswith("in-app-habit-day-")
