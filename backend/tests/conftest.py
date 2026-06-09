"""Shared fixtures for backend tests."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app import storage


@pytest.fixture(autouse=True)
def _isolated_storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Redirect storage to a temp directory so tests don't touch real data."""
    data_dir = tmp_path / ".data"
    entries_file = data_dir / "entries.json"
    outbound_nudges_file = data_dir / "outbound_nudges.json"
    monkeypatch.setattr(storage, "DATA_DIR", data_dir)
    monkeypatch.setattr(storage, "ENTRIES_FILE", entries_file)
    monkeypatch.setattr(storage, "OUTBOUND_NUDGES_FILE", outbound_nudges_file)


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def seed_entry(client: TestClient):
    """Helper: create one entry and return the response JSON."""
    payload = {"mood": 4, "energy": 7, "note": "Good day", "tags": ["exercise", "outdoors"]}
    resp = client.post("/api/entries", json=payload)
    assert resp.status_code == 201
    return resp.json()
