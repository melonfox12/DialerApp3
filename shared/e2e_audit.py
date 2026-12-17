"""Append-only JSONL log for Playwright E2E (enabled when DIALER_E2E_AUDIT_LOG is set)."""

import json
import os
import sys

from shared.dial_policy import matches_dial_pool
from shared.vocabulary import CALLBACK_DIAL_POOL_STATUS
from shared.infra import utc_now


def _log_path():
    return str(os.environ.get("DIALER_E2E_AUDIT_LOG") or "").strip()


def audit_enabled():
    return bool(_log_path())


def record_prospect_routing(lead, *, disposition=None, source="status"):
    """Log which dial lists and pipeline column apply after a status change."""
    path = _log_path()
    if not path:
        return
    moment = utc_now()
    lead = lead or {}
    lead_id = str(lead.get("id") or "")
    status = str(lead.get("status") or "")
    pipeline_step = str(lead.get("pipeline_step") or lead.get("pipeline_status") or "")
    dial_lists = []
    if matches_dial_pool(lead, "new", moment):
        dial_lists.append("new")
    if matches_dial_pool(lead, CALLBACK_DIAL_POOL_STATUS, moment):
        dial_lists.append("callbacks")
    entry = {
        "ts": moment.isoformat(),
        "event": "prospect_routed",
        "source": source,
        "lead_id": lead_id,
        "status": status,
        "disposition": str(disposition or lead.get("last_call_disposition") or ""),
        "pipeline_step": pipeline_step,
        "scheduled_until": lead.get("scheduled_until"),
        "dial_lists": dial_lists,
        "contact_name": lead.get("contact_name") or lead.get("name") or "",
    }
    line = json.dumps(entry, separators=(",", ":"))
    try:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
        print(f"[e2e-audit] {line}", file=sys.stderr, flush=True)
    except OSError as exc:
        print(f"[e2e-audit] write failed: {exc}", file=sys.stderr, flush=True)


def read_audit_lines():
    path = _log_path()
    if not path or not os.path.isfile(path):
        return []
    rows = []
    with open(path, encoding="utf-8") as handle:
        for raw in handle:
            text = raw.strip()
            if not text:
                continue
            try:
                rows.append(json.loads(text))
            except json.JSONDecodeError:
                rows.append({"event": "parse_error", "raw": text})
    return rows