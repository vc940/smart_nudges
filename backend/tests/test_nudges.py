"""Tests for smart nudge contract endpoint."""

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app import storage

class TestInAppNudge:
    def test_returns_empty_nudge_when_user_has_no_entries(self, client: TestClient):
        resp = client.get("/api/nudges/in-app")
        assert resp.status_code == 200
        assert resp.json() == {"nudge": None}

    def test_returns_casual_nudge_for_recent_light_activity(self, client: TestClient):
        client.post(
            "/api/entries",
            json={"mood": 2, "energy": 3, "note": "A rough afternoon", "tags": ["stress"]},
        )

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
        stale_timestamp = datetime.now(timezone.utc) - timedelta(days=5)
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

        resp = client.get("/api/nudges/in-app")
        assert resp.status_code == 200
        nudge = resp.json()["nudge"]
        assert nudge is not None
        assert nudge["id"] == "in-app-checkin-reframe"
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
