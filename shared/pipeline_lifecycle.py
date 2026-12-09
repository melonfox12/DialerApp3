"""Ten-step job lifecycle — single source of truth for pipeline_status."""

from __future__ import annotations

import re

PIPELINE_STATUSES = (
    {"key": "lead", "label": "Lead", "order": 1},
    {"key": "site_walk_booked", "label": "Site Walk Booked", "order": 2},
    {"key": "estimating", "label": "Estimating", "order": 3},
    {"key": "quote_sent", "label": "Quote Sent", "order": 4},
    {"key": "contract_deposit", "label": "Contract & Deposit", "order": 5},
    {"key": "schedule_mobilize", "label": "Schedule & Mobilize", "order": 6},
    {"key": "clean", "label": "Clean", "order": 7},
    {"key": "inspect", "label": "Inspect", "order": 8},
    {"key": "invoice_paid", "label": "Invoice & Get Paid", "order": 9},
    {"key": "follow_up", "label": "Follow Up", "order": 10},
)

PIPELINE_STATUS_KEYS = tuple(item["key"] for item in PIPELINE_STATUSES)
PIPELINE_STATUS_LABELS = {item["key"]: item["label"] for item in PIPELINE_STATUSES}
PIPELINE_STATUS_ORDER = {item["key"]: item["order"] for item in PIPELINE_STATUSES}
DEFAULT_PIPELINE_STATUS = "lead"

SITE_WALK_BOOKED_DISPOSITION = "site_walk_booked"
LEGACY_BOOKED_DISPOSITION = "booked"
CALLBACK_DISPOSITION = "callback"
QUOTE_SENT_DISPOSITION = "quote_sent"

QUOTE_LOST_REASONS = (
    "Price",
    "Timing",
    "Went with another sub",
    "No response",
    "Other",
)

_PIPELINE_IMPORT_HEADER = frozenset({
    "pipelinestatus",
    "pipeline_status",
    "status",
    "stage",
    "step",
})

_LEGACY_STATUS_ALIASES = {
    "conversation": "lead",
    "site_walk": "site_walk_booked",
    "estimate_quote": "estimating",
    "estimate and quote": "estimating",
    "site walk": "site_walk_booked",
}

_LEGACY_STEP_TO_STATUS = {
    "new": "lead",
    "no_answer": "lead",
    "follow_up": "lead",
    "booked": "site_walk_booked",
    "dialed": "lead",
    "call_1": "lead",
    "email_1": "lead",
    "linkedin_add": "lead",
    "call_2": "lead",
    "email_2": "lead",
    "linkedin_message": "lead",
    "call_3": "lead",
    "email_3": "lead",
    "any_channel": "lead",
    "qualified": "lead",
    "step_new": "lead",
    "conversation": "lead",
    "site_walk": "site_walk_booked",
    "estimate_quote": "estimating",
}


def _normalize_label(text: str) -> str:
    raw = str(text or "").strip().casefold()
    raw = raw.replace("&", "and")
    raw = re.sub(r"[^a-z0-9]+", " ", raw)
    return re.sub(r"\s+", " ", raw).strip()


def pipeline_status_rank(key: str) -> int:
    return PIPELINE_STATUS_ORDER.get(str(key or "").strip(), 0)


def can_auto_advance_pipeline_status(current: str, desired: str) -> bool:
    """Automatic moves (dialer, card actions) must not move backward."""
    cur = str(current or DEFAULT_PIPELINE_STATUS).strip() or DEFAULT_PIPELINE_STATUS
    nxt = str(desired or "").strip()
    if nxt not in PIPELINE_STATUS_ORDER:
        return False
    if cur not in PIPELINE_STATUS_ORDER:
        cur = DEFAULT_PIPELINE_STATUS
    return pipeline_status_rank(nxt) >= pipeline_status_rank(cur)


def map_legacy_pipeline_value(raw: str | None) -> str:
    key = str(raw or "").strip()
    if key in PIPELINE_STATUS_ORDER:
        return key
    folded = key.casefold().replace("-", "_")
    if folded in _LEGACY_STATUS_ALIASES:
        return _LEGACY_STATUS_ALIASES[folded]
    norm = _normalize_label(key).replace(" ", "_")
    if norm in _LEGACY_STATUS_ALIASES:
        return _LEGACY_STATUS_ALIASES[norm]
    if key in _LEGACY_STEP_TO_STATUS:
        return _LEGACY_STEP_TO_STATUS[key]
    if folded in _LEGACY_STEP_TO_STATUS:
        return _LEGACY_STEP_TO_STATUS[folded]
    return DEFAULT_PIPELINE_STATUS


def parse_pipeline_status_import(value) -> str | None:
    """Map CSV cell to a pipeline status key, or None if unmappable."""
    text = str(value if value is not None else "").strip()
    if not text:
        return None
    if text.isdigit():
        n = int(text)
        if 1 <= n <= len(PIPELINE_STATUSES):
            return PIPELINE_STATUSES[n - 1]["key"]
        return None
    folded = text.casefold().replace("-", "_").replace(" ", "_")
    if folded in PIPELINE_STATUS_ORDER:
        return folded
    if folded in _LEGACY_STATUS_ALIASES:
        return _LEGACY_STATUS_ALIASES[folded]
    norm_in = _normalize_label(text)
    for item in PIPELINE_STATUSES:
        if _normalize_label(item["label"]) == norm_in:
            return item["key"]
        if _normalize_label(item["key"].replace("_", " ")) == norm_in:
            return item["key"]
    if folded in _LEGACY_STEP_TO_STATUS:
        return _LEGACY_STEP_TO_STATUS[folded]
    return None


def is_pipeline_status_column_header(header: str) -> bool:
    return normalize_pipeline_import_header(header) in _PIPELINE_IMPORT_HEADER


def normalize_pipeline_import_header(header: str) -> str:
    return re.sub(r"[\s_]+", "", str(header or "").strip().lower())


def normalize_disposition_key(disposition: str | None) -> str:
    text = str(disposition or "").strip()
    if text == LEGACY_BOOKED_DISPOSITION:
        return SITE_WALK_BOOKED_DISPOSITION
    if text == "follow_up":
        return CALLBACK_DISPOSITION
    if text == "call_back":
        return CALLBACK_DISPOSITION
    return text


def disposition_display_label(disposition: str | None) -> str:
    key = normalize_disposition_key(disposition)
    if key == SITE_WALK_BOOKED_DISPOSITION:
        return "Site Walk Booked"
    if key == CALLBACK_DISPOSITION:
        return "Callback"
    if key == QUOTE_SENT_DISPOSITION:
        return "Quote Sent"
    if key == "no_answer":
        return "No answer"
    if key == "disqualified":
        return "Disqualified"
    if key == "wrong_number":
        return "Wrong number"
    return key.replace("_", " ").title() if key else ""


def pipeline_status_display(key: str) -> str:
    return PIPELINE_STATUS_LABELS.get(str(key or "").strip(), "Lead")


def pipeline_steps_for_board():
    """Column definitions for the pipeline kanban (label + key, lifecycle order)."""
    return [{"key": item["key"], "label": item["label"], "wait_hours": 0} for item in PIPELINE_STATUSES]