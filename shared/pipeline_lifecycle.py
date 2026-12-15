"""Nine-column sales pipeline — single source of truth for pipeline_status."""

from __future__ import annotations

import re

PIPELINE_STATUSES = (
    {
        "key": "new",
        "label": "New",
        "order": 1,
        "lifecycle": "1 Lead",
        "hint": "Imported from Lead Engine, not reached yet",
    },
    {
        "key": "right_person",
        "label": "Right person",
        "order": 2,
        "lifecycle": "1 Lead",
        "hint": "You've confirmed who decides on the final clean",
    },
    {
        "key": "timing_known",
        "label": "Timing known",
        "order": 3,
        "lifecycle": "2 Conversation",
        "hint": "You know the next turnover date",
    },
    {
        "key": "walk_booked",
        "label": "Walk booked",
        "order": 4,
        "lifecycle": "3 Site walk",
        "hint": "A date and time are agreed",
    },
    {
        "key": "quoted",
        "label": "Quoted",
        "order": 5,
        "lifecycle": "4 Estimate and quote",
        "hint": "The written quote is sent",
    },
    {
        "key": "won",
        "label": "Won",
        "order": 6,
        "lifecycle": "5 Contract and deposit",
        "hint": "Signed and the deposit is invoiced",
    },
    {
        "key": "scheduled",
        "label": "Scheduled",
        "order": 7,
        "lifecycle": "6 Schedule and mobilize",
        "hint": "Crew and dates confirmed",
    },
    {
        "key": "done",
        "label": "Done",
        "order": 8,
        "lifecycle": "7–10 Clean to paid",
        "hint": "Cleaned, inspected, invoiced, paid, followed up",
    },
    {
        "key": "lost_not_a_fit",
        "label": "Lost / Not a fit",
        "order": 9,
        "lifecycle": "",
        "hint": "They said no, or they never buy cleaning",
    },
)

PIPELINE_STATUS_KEYS = tuple(item["key"] for item in PIPELINE_STATUSES)
PIPELINE_STATUS_LABELS = {item["key"]: item["label"] for item in PIPELINE_STATUSES}
PIPELINE_STATUS_ORDER = {item["key"]: item["order"] for item in PIPELINE_STATUSES}
PIPELINE_STATUS_HINTS = {item["key"]: item["hint"] for item in PIPELINE_STATUSES}
PIPELINE_STATUS_LIFECYCLE = {item["key"]: item["lifecycle"] for item in PIPELINE_STATUSES}
DEFAULT_PIPELINE_STATUS = "new"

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
    "lead": "new",
    "conversation": "right_person",
    "site_walk": "walk_booked",
    "site_walk_booked": "walk_booked",
    "estimate_quote": "quoted",
    "estimate and quote": "quoted",
    "estimating": "walk_booked",
    "quote_sent": "quoted",
    "contract_deposit": "won",
    "contract and deposit": "won",
    "schedule_mobilize": "scheduled",
    "schedule and mobilize": "scheduled",
    "clean": "done",
    "inspect": "done",
    "invoice_paid": "done",
    "invoice and get paid": "done",
    "follow_up": "done",
    "lost": "lost_not_a_fit",
    "not a fit": "lost_not_a_fit",
}

_LEGACY_STEP_TO_STATUS = {
    "new": "new",
    "no_answer": "new",
    "follow_up": "new",
    "booked": "walk_booked",
    "dialed": "new",
    "call_1": "new",
    "email_1": "new",
    "linkedin_add": "new",
    "call_2": "new",
    "email_2": "new",
    "linkedin_message": "new",
    "call_3": "new",
    "email_3": "new",
    "any_channel": "new",
    "qualified": "new",
    "step_new": "new",
    "conversation": "right_person",
    "site_walk": "walk_booked",
    "estimate_quote": "quoted",
    "lead": "new",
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
    mapped = map_legacy_pipeline_value(text)
    return mapped if mapped != DEFAULT_PIPELINE_STATUS or norm_in in ("new", "lead") else None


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
    if text in ("moved up", "moved_up_qualified"):
        return "moved_up"
    return text


def disposition_display_label(disposition: str | None) -> str:
    key = normalize_disposition_key(disposition)
    if key == SITE_WALK_BOOKED_DISPOSITION:
        return "Walk booked"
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
    return PIPELINE_STATUS_LABELS.get(str(key or "").strip(), "New")


def pipeline_steps_for_board():
    """Column definitions for the pipeline kanban."""
    return [
        {
            "key": item["key"],
            "label": item["label"],
            "wait_hours": 0,
            "hint": item["hint"],
            "lifecycle": item["lifecycle"],
        }
        for item in PIPELINE_STATUSES
    ]