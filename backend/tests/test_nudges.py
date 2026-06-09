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
