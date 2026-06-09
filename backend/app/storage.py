"""File-based JSON storage for entries and nudge deliveries.

All data is stored in `.data/entries.json` as a JSON array.
This is intentionally simple — no database, no ORM.
"""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .models.entry import Entry

DATA_DIR = Path(__file__).parent.parent / ".data"
ENTRIES_FILE = DATA_DIR / "entries.json"
OUTBOUND_NUDGES_FILE = DATA_DIR / "outbound_nudges.json"
EXPERIMENT_ASSIGNMENT_FILE = DATA_DIR / "experiment_assignment.json"
NUDGE_TELEMETRY_FILE = DATA_DIR / "nudge_telemetry.json"


def _ensure_data_dir():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not ENTRIES_FILE.exists():
        ENTRIES_FILE.write_text("[]", encoding="utf-8")
    if not OUTBOUND_NUDGES_FILE.exists():
        OUTBOUND_NUDGES_FILE.write_text("[]", encoding="utf-8")
    if not EXPERIMENT_ASSIGNMENT_FILE.exists():
        EXPERIMENT_ASSIGNMENT_FILE.write_text("{}", encoding="utf-8")
    if not NUDGE_TELEMETRY_FILE.exists():
        NUDGE_TELEMETRY_FILE.write_text("[]", encoding="utf-8")


def _read_all() -> list[dict]:
    _ensure_data_dir()
    raw = ENTRIES_FILE.read_text(encoding="utf-8")
    return json.loads(raw)


def _write_all(entries: list[dict]):
    _ensure_data_dir()
    ENTRIES_FILE.write_text(
        json.dumps(entries, indent=2, default=str), encoding="utf-8"
    )


def list_entries(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> list[Entry]:
    raw = _read_all()
    entries = [Entry(**e) for e in raw]
    entries.sort(key=lambda e: e.timestamp, reverse=True)

    if start_date:
        entries = [e for e in entries if str(e.timestamp.date()) >= start_date]
    if end_date:
        entries = [e for e in entries if str(e.timestamp.date()) <= end_date]

    return entries


def get_entry(entry_id: str) -> Optional[Entry]:
    raw = _read_all()
    for e in raw:
        if e["id"] == entry_id:
            return Entry(**e)
    return None


def create_entry(entry: Entry) -> Entry:
    raw = _read_all()
    raw.append(entry.model_dump(mode="json"))
    _write_all(raw)
    return entry


def delete_entry(entry_id: str) -> bool:
    raw = _read_all()
    updated = [e for e in raw if e["id"] != entry_id]
    if len(updated) == len(raw):
        return False
    _write_all(updated)
    return True


def _read_outbound_nudge_log() -> list[str]:
    _ensure_data_dir()
    raw = OUTBOUND_NUDGES_FILE.read_text(encoding="utf-8")
    return json.loads(raw)


def _write_outbound_nudge_log(sent_at_iso: list[str]):
    _ensure_data_dir()
    OUTBOUND_NUDGES_FILE.write_text(
        json.dumps(sent_at_iso, indent=2), encoding="utf-8"
    )


def record_outbound_nudge_delivery(now: datetime | None = None):
    if now is None:
        now = datetime.now(timezone.utc)
    sent = _read_outbound_nudge_log()
    sent.append(now.isoformat())
    _write_outbound_nudge_log(sent)


def outbound_nudge_sent_today(now: datetime | None = None) -> bool:
    if now is None:
        now = datetime.now(timezone.utc)

    today = now.date()
    for sent_at in _read_outbound_nudge_log():
        sent_timestamp = datetime.fromisoformat(sent_at)
        if sent_timestamp.tzinfo is None:
            sent_timestamp = sent_timestamp.replace(tzinfo=timezone.utc)
        if sent_timestamp.astimezone(timezone.utc).date() == today:
            return True
    return False


def get_experiment_assignment() -> Optional[dict]:
    _ensure_data_dir()
    raw = EXPERIMENT_ASSIGNMENT_FILE.read_text(encoding="utf-8")
    payload = json.loads(raw)
    if not payload:
        return None
    return payload


def save_experiment_assignment(assignment: dict):
    _ensure_data_dir()
    EXPERIMENT_ASSIGNMENT_FILE.write_text(
        json.dumps(assignment, indent=2), encoding="utf-8"
    )


def list_nudge_telemetry() -> list[dict]:
    _ensure_data_dir()
    raw = NUDGE_TELEMETRY_FILE.read_text(encoding="utf-8")
    return json.loads(raw)


def record_nudge_telemetry(event: dict):
    events = list_nudge_telemetry()
    events.append(event)
    _ensure_data_dir()
    NUDGE_TELEMETRY_FILE.write_text(json.dumps(events, indent=2), encoding="utf-8")
