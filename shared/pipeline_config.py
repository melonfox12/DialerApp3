"""CRM pipeline board columns (ten-step job lifecycle via pipeline_status)."""

import json
import re
from copy import deepcopy

from shared.pipeline_lifecycle import (
    DEFAULT_PIPELINE_STATUS,
    PIPELINE_STATUSES,
    map_legacy_pipeline_value,
    pipeline_steps_for_board,
)
from shared.vocabulary import (
    PIPELINE_BOOKED_STEP,
    PIPELINE_FOLLOW_UP_STEP,
    PIPELINE_NEW_STEP,
    PIPELINE_NO_ANSWER_STEP,
    PIPELINE_STEPS as DEFAULT_PIPELINE_STEPS,
)

_PIPELINE_STEP_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,62}$")
_MAX_PIPELINE_KEY_LEN = 63

LOCKED_PIPELINE_KEYS = frozenset({
    PIPELINE_NEW_STEP,
    PIPELINE_NO_ANSWER_STEP,
    PIPELINE_FOLLOW_UP_STEP,
    PIPELINE_BOOKED_STEP,
})


def normalize_pipeline_step_key(raw):
    """Turn user input into a valid step key: lowercase, letters/digits, underscores between words."""
    s = str(raw or "").strip().lower()
    parts = []
    buf = []
    for ch in s:
        if "a" <= ch <= "z" or ch.isdigit():
            buf.append(ch)
        else:
            if buf:
                parts.append("".join(buf))
                buf = []
    if buf:
        parts.append("".join(buf))
    key = "_".join(parts)
    key = key.strip("_")
    if not key:
        return ""
    if key[0].isdigit():
        key = "step_" + key
    if len(key) > _MAX_PIPELINE_KEY_LEN:
        key = key[:_MAX_PIPELINE_KEY_LEN].rstrip("_")
    if not key or not key[0].isalpha():
        return ""
    return key


_DEFAULT_BY_KEY = {item["key"]: dict(item) for item in DEFAULT_PIPELINE_STEPS}


def _as_step_dict(raw):
    if not isinstance(raw, dict):
        return None
    key = normalize_pipeline_step_key(raw.get("key"))
    label = str(raw.get("label") or "").strip()
    try:
        wait_hours = int(float(raw.get("wait_hours")))
    except (TypeError, ValueError):
        return None
    if not key or not label:
        return None
    if key in LOCKED_PIPELINE_KEYS:
        return None
    if not _PIPELINE_STEP_KEY_RE.match(key):
        return None
    if wait_hours < 0 or wait_hours > 24 * 365:
        return None
    if len(label) > 120:
        return None
    return {"key": key, "label": label, "wait_hours": wait_hours}


def parse_custom_pipeline_steps_json(text):
    """Legacy custom steps JSON is ignored; pipeline is fixed to four disposition columns."""
    return [], None


def merge_pipeline_steps(custom_tail):
    """Full ordered column list for the pipeline board."""
    return pipeline_steps_for_board()


def resolve_pipeline_steps(account_values):
    """Steps for API/catalog from env/account settings."""
    return merge_pipeline_steps([])


def validate_pipeline_tail_payload(steps):
    """Custom pipeline tails are no longer editable."""
    return None, "Pipeline columns are fixed to the ten-step job lifecycle."


def migrate_leads_pipeline_keys(leads, old_keys, new_keys, send_info_step, dialed_step):
    """Remap pipeline_step when step keys change. Returns lead ids touched."""
    follow_up = PIPELINE_FOLLOW_UP_STEP
    no_answer = PIPELINE_NO_ANSWER_STEP
    legacy_map = {
        "dialed": no_answer,
        "call_1": follow_up,
        "email_1": follow_up,
        "linkedin_add": follow_up,
        "call_2": follow_up,
        "email_2": follow_up,
        "linkedin_message": follow_up,
        "call_3": follow_up,
        "email_3": follow_up,
        "any_channel": follow_up,
        "qualified": follow_up,
    }
    new_keys = set(new_keys)
    touched = []

    for lead in leads:
        changed = False
        ps = str(lead.get("pipeline_step") or lead.get("pipeline_status") or "").strip()
        mapped = map_legacy_pipeline_value(ps)
        current = str(lead.get("pipeline_status") or "").strip()
        if mapped != current:
            lead["pipeline_status"] = mapped
            lead["pipeline_step"] = mapped
            changed = True
        elif not current:
            lead["pipeline_status"] = DEFAULT_PIPELINE_STATUS
            changed = True
        if changed:
            touched.append(lead["id"])
    return touched