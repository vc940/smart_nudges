"""Tests for smart nudge contract endpoint."""

from datetime import datetime, timezone

from fastapi.testclient import TestClient


class TestInAppNudge:
    def test_returns_empty_nudge_when_user_has_no_entries(self, client: TestClient):
        resp = client.get("/api/nudges/in-app")
        assert resp.status_code == 200
        assert resp.json() == {"nudge": None}

    def test_returns_nudge_payload_when_user_has_entries(self, client: TestClient):
        client.post(
            "/api/entries",
            json={"mood": 2, "energy": 3, "note": "A rough afternoon", "tags": ["stress"]},
        )

        resp = client.get("/api/nudges/in-app")
        assert resp.status_code == 200
        payload = resp.json()
        assert payload["nudge"] is not None

        nudge = payload["nudge"]
        assert nudge["id"] == "in-app-checkin-reframe"
        assert nudge["channel"] == "in_app"
        assert nudge["title"] == "Quick reset"
        assert "One small reflection can shift your next hour." in nudge["message"]
        assert nudge["cta"] == {
            "label": "Log again",
            "path": "/log",
        }
        # Stable, ISO-8601 UTC timestamp contract
        datetime.fromisoformat(nudge["generated_at"].replace("Z", "+00:00")).astimezone(
            timezone.utc
        )
