"""Persist activity_events for the daily activity log (local JSON or Supabase)."""

from __future__ import annotations

import json
import threading
import uuid
from pathlib import Path

from shared.activity_rules import (
    EVENT_CALLBACK_SCHEDULED,
    EVENT_WALK_BOOKED,
    EVENT_WALK_CANCELLED,
    EVENT_WALK_COMPLETED,
    EVENT_WALK_RESCHEDULED,
)


def _events_path(crm_path):
    path = Path(crm_path)
    if path.is_dir() or not path.suffix:
        return path / "activity_events.json"
    return path.with_name("activity_events.json")


class LocalActivityEventsStore:
    def __init__(self, crm_path):
        self.path = _events_path(crm_path)
        self.lock = threading.RLock()
        self.rows = []
        self.revision = 0
        self.load()

    def load(self):
        with self.lock:
            try:
                if self.path.is_file():
                    data = json.loads(self.path.read_text(encoding="utf-8"))
                    self.rows = data if isinstance(data, list) else []
                else:
                    self.rows = []
            except (OSError, json.JSONDecodeError):
                self.rows = []

    def save(self):
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.path.with_suffix(".json.tmp")
            temp.write_text(json.dumps(self.rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            temp.replace(self.path)
            self.revision += 1

    def snapshot(self):
        with self.lock:
            return [dict(row) for row in self.rows]

    def append(self, event):
        row = dict(event)
        row.setdefault("id", str(uuid.uuid4()))
        with self.lock:
            self.rows.append(row)
            self.save()
        return row


class SupabaseActivityEventsStore:
    def __init__(self, client, user_id=None):
        self.client = client
        self.user_id = user_id
        self.lock = threading.RLock()
        self.revision = 0

    def _scope(self, params=None):
        scoped = dict(params or {})
        if self.user_id:
            scoped["user_id"] = f"eq.{self.user_id}"
        return scoped

    def snapshot(self):
        with self.lock:
            rows = self.client.select_all(
                "activity_events",
                self._scope({"select": "*", "order": "occurred_at.asc"}),
            )
            return [dict(row) for row in rows if isinstance(row, dict)]

    def append(self, event):
        row = dict(event)
        row.setdefault("id", str(uuid.uuid4()))
        if self.user_id:
            row["user_id"] = self.user_id
        with self.lock:
            inserted = self.client.request(
                "POST",
                "activity_events",
                None,
                row,
                "return=representation",
            )
            self.revision += 1
        if inserted and isinstance(inserted[0], dict):
            return dict(inserted[0])
        return row


def new_callback_event(prospect_id, occurred_at, *, scheduled_until, call_log_id=None):
    return {
        "prospect_id": prospect_id,
        "kind": EVENT_CALLBACK_SCHEDULED,
        "occurred_at": occurred_at,
        "counts_for_stats": True,
        "disposition": "callback",
        "scheduled_until": scheduled_until,
        "call_log_id": call_log_id or "",
    }


def new_walk_booked_event(prospect_id, occurred_at, *, disposition, scheduled_until=None):
    return {
        "prospect_id": prospect_id,
        "kind": EVENT_WALK_BOOKED,
        "occurred_at": occurred_at,
        "counts_for_stats": True,
        "disposition": disposition,
        "scheduled_until": scheduled_until or "",
    }


def new_walk_rescheduled_event(prospect_id, occurred_at, *, disposition, scheduled_until=None):
    return {
        "prospect_id": prospect_id,
        "kind": EVENT_WALK_RESCHEDULED,
        "occurred_at": occurred_at,
        "counts_for_stats": False,
        "disposition": disposition,
        "scheduled_until": scheduled_until or "",
    }


def new_walk_cancelled_event(prospect_id, occurred_at, *, disposition=None):
    return {
        "prospect_id": prospect_id,
        "kind": EVENT_WALK_CANCELLED,
        "occurred_at": occurred_at,
        "counts_for_stats": False,
        "disposition": disposition or "",
    }


def new_walk_completed_event(prospect_id, occurred_at):
    return {
        "prospect_id": prospect_id,
        "kind": EVENT_WALK_COMPLETED,
        "occurred_at": occurred_at,
        "counts_for_stats": False,
    }