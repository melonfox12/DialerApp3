"""Call workflow statuses (dial pool) — separate from pipeline_status."""

from __future__ import annotations

# Disposition keys the dialer CRM buttons use.
MOVED_UP_DISPOSITION = "moved_up"
CALLBACK_DISPOSITION_KEY = "callback"
DISQUALIFIED_DISPOSITION = "disqualified"

CALL_WORKFLOW_STATUS_KEYS = ("new", "dialed", "moved_up", "disqualified")