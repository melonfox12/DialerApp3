"""Server-side pipeline_status rules after call dispositions (cannot be skipped from the client)."""

from __future__ import annotations

from datetime import datetime, timezone

from shared.dial_policy import is_connected_call_log_entry
from shared.infra import utc_now
from shared.pipeline_lifecycle import (
    DEFAULT_PIPELINE_STATUS,
    PIPELINE_CONVERSATION_MIN_SECONDS,
    PIPELINE_STATUS_LABELS,
    SITE_WALK_BOOKED_DISPOSITION,
    can_set_pipeline_status,
    normalize_disposition_key,
)
from shared.vocabulary import NOT_CONNECTED_CALL_ANSWERS


def pipeline_status_display(key: str) -> str:
    return PIPELINE_STATUS_LABELS.get(str(key or "").strip(), "Lead")


def _talk_seconds_from_connect(call: dict | None, call_log_entry: dict | None) -> int:
    if call_log_entry and isinstance(call_log_entry.get("duration_seconds"), (int, float)):
        return max(0, int(call_log_entry["duration_seconds"]))
    if not call:
        return 0
    connected_at = call.get("connected_at")
    if not connected_at:
        return 0
    try:
        start = datetime.fromisoformat(str(connected_at))
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
        end_text = None
        if call_log_entry:
            end_text = call_log_entry.get("ended_at")
        if not end_text:
            end_text = call.get("ended_at")
        if end_text:
            finish = datetime.fromisoformat(str(end_text))
            if finish.tzinfo is None:
                finish = finish.replace(tzinfo=timezone.utc)
        else:
            finish = datetime.now(timezone.utc)
        return max(0, int((finish - start).total_seconds()))
    except (TypeError, ValueError):
        return 0


def call_was_live_connection(call: dict | None, call_log_entry: dict | None) -> bool:
    if call_log_entry:
        if not is_connected_call_log_entry(call_log_entry):
            return False
        answered = str(call_log_entry.get("answered_by") or "")
        return answered not in NOT_CONNECTED_CALL_ANSWERS
    if not call:
        return False
    if not call.get("picked_up"):
        return False
    if str(call.get("answered_by") or "") == "voicemail":
        return False
    return True


def _commit_status(lead: dict, new_status: str):
    now = utc_now().isoformat()
    lead["pipeline_status"] = new_status
    lead["pipeline_status_updated_at"] = now
    return new_status, f"Moved to {pipeline_status_display(new_status)}"


def apply_pipeline_rules_for_call(lead: dict, call: dict | None, disposition: str | None, *, call_log_entry: dict | None = None):
    """
    Return (new_status_or_none, toast_label_or_none). Mutates lead when advancing.
    """
    disp = normalize_disposition_key(disposition)
    current = str(lead.get("pipeline_status") or DEFAULT_PIPELINE_STATUS).strip() or DEFAULT_PIPELINE_STATUS

    if disp == SITE_WALK_BOOKED_DISPOSITION:
        if can_set_pipeline_status(current, "site_walk"):
            return _commit_status(lead, "site_walk")
        return None, None

    if not call_was_live_connection(call, call_log_entry):
        return None, None

    talk = _talk_seconds_from_connect(call, call_log_entry)
    if talk < PIPELINE_CONVERSATION_MIN_SECONDS:
        return None, None

    if current != "lead":
        return None, None

    if not can_set_pipeline_status(current, "conversation"):
        return None, None
    return _commit_status(lead, "conversation")