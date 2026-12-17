"""Prospect row shape (DB snake_case), API JSON, and CSV header mapping."""

from __future__ import annotations

import re
from datetime import date, datetime, timezone
from typing import Any

LEAD_TIERS = ("A", "B", "C", "D")

# Minimum to enter the dialer: phone. Defaults applied for the rest on import / manual add.
CORE_IMPORT_REQUIRED_KEYS = ("phone",)
# Always present on a lead row so dialer, pool, pipeline, and CRM table can function.
CORE_IMPORT_ENSURED_KEYS = (
    "company",
    "contact_name",
    "status",
    "timezone",
    "pipeline_status",
    "pipeline_step",
    "lead_tier",
)

IMPORT_FIELDS_KEY = "import_fields"
IMPORT_FIELD_KEY_PREFIX = "import:"

REMOVED_HEADER_TOKENS = frozenset({
    "score",
    "websitephone",
    "phonesource",
    "websitephonesource",
    "websitesource",
    "websiteconfidence",
    "websiteevidence",
    "previouswebsite",
    "extractedwebsite",
    "sourceid",
    "matchedaddress",
    "lookupnotes",
    "propertyuse",
    "dayssincesignal",
})

PROSPECT_DB_COLUMNS = (
    "id",
    "user_id",
    "created_at",
    "updated_at",
    "archived_at",
    "company",
    "contact_name",
    "decision_maker",
    "decision_maker_title",
    "phone",
    "direct_line",
    "alt_phone",
    "email",
    "street",
    "city",
    "state",
    "zip",
    "town",
    "lead_tier",
    "buyer_type",
    "lead_score",
    "score_reasons",
    "signal",
    "signal_date",
    "now_open_or_moved",
    "category",
    "property_type",
    "hygiene_focus",
    "website",
    "county",
    "providers_listed",
    "source",
    "source_file",
    "property_verdict",
    "residential_check",
    "remote_or_mobile",
    "shared_address",
    "suite_in_address",
    "status",
    "scheduled_until",
    "timezone",
    "transcript",
    "call_log",
    "pipeline_step",
    "pipeline_step_entered_at",
    "pipeline_status",
    "pipeline_status_updated_at",
    "next_action",
    "next_action_date",
    "next_action_time",
    "next_action_set_manually",
    "project_name",
    "expected_turnover_date",
    "scope_notes",
    "site_walk_at",
    "site_walk_completed_at",
    "quote_sent_at",
    "lost_reason",
    "job_start_date",
    "clean_last_day",
    "payment_terms_days",
    "pipeline_history",
    "status_history",
    "booked_at",
    "passed_at",
    "agent_reserved_name",
    "agent_reserved_id",
    "import_fields",
)

REP_FACING_KEYS = (
    "company",
    "contact_name",
    "decision_maker",
    "decision_maker_title",
    "phone",
    "direct_line",
    "alt_phone",
    "email",
    "street",
    "city",
    "state",
    "zip",
    "town",
    "lead_tier",
    "buyer_type",
    "lead_score",
    "score_reasons",
    "signal",
    "signal_date",
    "now_open_or_moved",
    "category",
    "property_type",
    "hygiene_focus",
    "website",
    "project_name",
    "expected_turnover_date",
    "scope_notes",
    "town",
    "buyer_type",
)

INTERNAL_KEYS = (
    "county",
    "providers_listed",
    "source",
    "source_file",
    "property_verdict",
    "residential_check",
    "remote_or_mobile",
    "shared_address",
    "suite_in_address",
    "timezone",
)

WORKFLOW_KEYS = (
    "status",
    "scheduled_until",
    "transcript",
    "call_log",
    "pipeline_step",
    "pipeline_step_entered_at",
    "pipeline_status",
    "pipeline_status_updated_at",
    "pipeline_history",
    "status_history",
    "booked_at",
    "passed_at",
    "agent_reserved_name",
    "agent_reserved_id",
)

# CamelCase keys for TypeScript / generated types (wire format matches snake_case in JSON API).
CAMEL_BY_SNAKE = {
    "contact_name": "contactName",
    "decision_maker": "decisionMaker",
    "decision_maker_title": "decisionMakerTitle",
    "direct_line": "directLine",
    "alt_phone": "altPhone",
    "project_name": "projectName",
    "expected_turnover_date": "expectedTurnoverDate",
    "scope_notes": "scopeNotes",
    "town": "town",
    "buyer_type": "buyerType",
    "lead_tier": "leadTier",
    "lead_score": "leadScore",
    "score_reasons": "scoreReasons",
    "signal_date": "signalDate",
    "now_open_or_moved": "nowOpenOrMoved",
    "property_type": "propertyType",
    "hygiene_focus": "hygieneFocus",
    "providers_listed": "providersListed",
    "source_file": "sourceFile",
    "property_verdict": "propertyVerdict",
    "residential_check": "residentialCheck",
    "remote_or_mobile": "remoteOrMobile",
    "shared_address": "sharedAddress",
    "suite_in_address": "suiteInAddress",
    "created_at": "createdAt",
    "updated_at": "updatedAt",
    "archived_at": "archivedAt",
    "scheduled_until": "scheduledUntil",
    "call_log": "callLog",
    "pipeline_step": "pipelineStep",
    "pipeline_step_entered_at": "pipelineStepEnteredAt",
    "pipeline_status": "pipelineStatus",
    "pipeline_status_updated_at": "pipelineStatusUpdatedAt",
    "pipeline_history": "pipelineHistory",
    "status_history": "statusHistory",
    "booked_at": "bookedAt",
    "passed_at": "passedAt",
    "days_since_signal": "daysSinceSignal",
}


def normalize_header(label: str) -> str:
    return re.sub(r"[\s_]+", "", str(label or "").strip().lower())


_HEADER_TO_FIELD = {
    "prospect": "contact_name",
    "name": "contact_name",
    "contactname": "contact_name",
    "contact": "contact_name",
    "company": "company",
    "business": "company",
    "businessname": "company",
    "organization": "company",
    "organisation": "company",
    "officemanager": "decision_maker",
    "decisionmaker": "decision_maker",
    "dmname": "decision_maker",
    "decisionmakertitle": "decision_maker_title",
    "dmtitle": "decision_maker_title",
    "directline": "direct_line",
    "projectname": "project_name",
    "expectedturnoverdate": "expected_turnover_date",
    "turnoverdate": "expected_turnover_date",
    "scopenotes": "scope_notes",
    "phone": "phone",
    "phonenumber": "phone",
    "websitephone": "phone",
    "mobile": "phone",
    "cell": "phone",
    "telephone": "phone",
    "businessphone": "phone",
    "altphone": "alt_phone",
    "alternatephone": "alt_phone",
    "phone2": "alt_phone",
    "email": "email",
    "street": "street",
    "address": "street",
    "city": "city",
    "state": "state",
    "zip": "zip",
    "zipcode": "zip",
    "postal": "zip",
    "leadtier": "lead_tier",
    "tier": "lead_tier",
    "town": "town",
    "leadtown": "town",
    "buyertype": "buyer_type",
    "buyer": "buyer_type",
    "leadscore": "lead_score",
    "scorereasons": "score_reasons",
    "signal": "signal",
    "signaldate": "signal_date",
    "nowopenormoved": "now_open_or_moved",
    "nowopen": "now_open_or_moved",
    "category": "category",
    "businesstype": "category",
    "industry": "category",
    "propertytype": "property_type",
    "hygienefocus": "hygiene_focus",
    "website": "website",
    "url": "website",
    "extractedwebsite": "website",
    "previouswebsite": "website",
    "county": "county",
    "providerslisted": "providers_listed",
    "source": "source",
    "sourcefile": "source_file",
    "propertyverdict": "property_verdict",
    "residentialcheck": "residential_check",
    "remotemobile": "remote_or_mobile",
    "remoteormobile": "remote_or_mobile",
    "sharedaddress": "shared_address",
    "suiteinaddress": "suite_in_address",
    "timezone": "timezone",
    "tz": "timezone",
    "callstatus": "status",
    "status": "status",
}

# Headers we intentionally ignore (removed legacy columns).
_IGNORE_HEADERS = REMOVED_HEADER_TOKENS | frozenset({"id", "uuid", "leadid", "prospectid"})


def import_field_slug(label: str) -> str:
    text = re.sub(r"[^a-z0-9]+", "_", str(label or "").strip().lower())
    text = text.strip("_")
    return text or "column"


def merge_import_column_catalog(catalog, entries):
    """Merge {key, label} entries; stable order (existing first, then new)."""
    if not isinstance(catalog, list):
        catalog = []
    by_key = {str(item.get("key") or ""): item for item in catalog if isinstance(item, dict) and item.get("key")}
    for entry in entries or []:
        if not isinstance(entry, dict):
            continue
        key = str(entry.get("key") or "").strip()
        label = str(entry.get("label") or "").strip()
        if not key or not label:
            continue
        if key in by_key:
            by_key[key]["label"] = label
        else:
            by_key[key] = {"key": key, "label": label}
    ordered_keys = [item["key"] for item in catalog if item.get("key") in by_key]
    for key in by_key:
        if key not in ordered_keys:
            ordered_keys.append(key)
    return [by_key[key] for key in ordered_keys]


def ensure_core_lead_fields(lead: dict) -> dict:
    """Fill core workflow keys when missing (after CSV / manual import)."""
    if not isinstance(lead, dict):
        return lead
    from shared.pipeline_lifecycle import DEFAULT_PIPELINE_STATUS

    defaults = {
        "company": "",
        "contact_name": "",
        "status": "new",
        "timezone": "Unknown",
        "pipeline_status": DEFAULT_PIPELINE_STATUS,
        "pipeline_step": DEFAULT_PIPELINE_STATUS,
        "lead_tier": "C",
    }
    for key, value in defaults.items():
        if lead.get(key) in (None, ""):
            lead[key] = value
    if not lead.get("pipeline_step"):
        lead["pipeline_step"] = lead.get("pipeline_status") or DEFAULT_PIPELINE_STATUS
    if not isinstance(lead.get(IMPORT_FIELDS_KEY), dict):
        lead[IMPORT_FIELDS_KEY] = {}
    return lead


def lead_import_field_value(lead: dict, slug: str) -> str:
    extra = lead.get(IMPORT_FIELDS_KEY)
    if isinstance(extra, dict):
        value = extra.get(slug)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def map_csv_header(label: str) -> str | None:
    key = normalize_header(label)
    if key in _IGNORE_HEADERS:
        return None
    if key in _HEADER_TO_FIELD:
        return _HEADER_TO_FIELD[key]
    if key == "score":
        return "__score_fallback__"
    return None


_PIPELINE_CARD_FIELD_DEFAULTS = {
    "decision_maker_title": "",
    "direct_line": "",
    "project_name": "",
    "expected_turnover_date": None,
    "scope_notes": "",
    "town": "",
    "buyer_type": "",
}


def normalize_legacy_lead(lead: dict) -> dict:
    if not isinstance(lead, dict):
        return lead
    legacy = str(lead.get("office_manager") or "").strip()
    if legacy and not str(lead.get("decision_maker") or "").strip():
        lead["decision_maker"] = legacy
    if "office_manager" in lead:
        del lead["office_manager"]
    for key, default in _PIPELINE_CARD_FIELD_DEFAULTS.items():
        if key not in lead or lead.get(key) is None:
            lead[key] = default if default is not None else ""
    if lead.get(IMPORT_FIELDS_KEY) is None:
        lead[IMPORT_FIELDS_KEY] = {}
    elif not isinstance(lead.get(IMPORT_FIELDS_KEY), dict):
        lead[IMPORT_FIELDS_KEY] = {}
    return lead


def display_name(lead: dict) -> str:
    return (
        str(lead.get("contact_name") or "").strip()
        or str(lead.get("company") or "").strip()
        or str(lead.get("phone") or "").strip()
        or "Prospect"
    )


def days_since_signal(lead: dict, *, today: date | None = None) -> int | None:
    raw = lead.get("signal_date")
    if not raw:
        return None
    try:
        if isinstance(raw, date):
            signal_day = raw
        else:
            signal_day = date.fromisoformat(str(raw)[:10])
    except ValueError:
        return None
    ref = today or datetime.now(timezone.utc).date()
    return max(0, (ref - signal_day).days)


def _coerce_bool(value: Any) -> bool | None:
    if value is None or value == "":
        return None
    text = str(value).strip().lower()
    if text in ("1", "true", "yes", "y"):
        return True
    if text in ("0", "false", "no", "n"):
        return False
    return None


def row_from_db(record: dict) -> dict:
    """Normalize a Supabase prospects row into an in-memory lead dict."""
    if not isinstance(record, dict):
        raise ValueError("Invalid prospect row")
    lead = {key: record.get(key) for key in PROSPECT_DB_COLUMNS if key in record or key not in ("user_id",)}
    legacy_manager = str(record.get("office_manager") or "").strip()
    if legacy_manager and not str(lead.get("decision_maker") or "").strip():
        lead["decision_maker"] = legacy_manager
    lead["id"] = str(record.get("id", ""))
    if record.get("user_id"):
        lead["user_id"] = str(record["user_id"])
    for key in ("transcript", "call_log", "pipeline_history", "status_history"):
        if lead.get(key) is None:
            lead[key] = []
    from shared.pipeline_lifecycle import DEFAULT_PIPELINE_STATUS, map_legacy_pipeline_value

    raw_ps = str(lead.get("pipeline_status") or "").strip()
    if not raw_ps:
        raw_ps = str(lead.get("pipeline_step") or "").strip()
    lead["pipeline_status"] = map_legacy_pipeline_value(raw_ps) if raw_ps else DEFAULT_PIPELINE_STATUS
    lead["pipeline_step"] = lead["pipeline_status"]
    from shared.pipeline_lifecycle import SITE_WALK_BOOKED_DISPOSITION

    for entry in lead.get("call_log") or []:
        if isinstance(entry, dict) and str(entry.get("outcome") or "") == "booked":
            entry["outcome"] = SITE_WALK_BOOKED_DISPOSITION
    disp_field = lead.get("last_call_disposition")
    if str(disp_field or "") == "booked":
        lead["last_call_disposition"] = SITE_WALK_BOOKED_DISPOSITION
    lead["days_since_signal"] = days_since_signal(lead)
    if lead.get(IMPORT_FIELDS_KEY) is None:
        lead[IMPORT_FIELDS_KEY] = {}
    elif not isinstance(lead.get(IMPORT_FIELDS_KEY), dict):
        lead[IMPORT_FIELDS_KEY] = {}
    return normalize_legacy_lead(lead)


_SKIP_DB_WRITE = frozenset({"days_since_signal"})


def db_payload_from_lead(lead: dict, *, user_id: str | None = None, for_insert: bool = False) -> dict:
    payload = {}
    for key in PROSPECT_DB_COLUMNS:
        if key in _SKIP_DB_WRITE:
            continue
        if key == "id" and for_insert:
            continue
        if key == "user_id":
            if user_id:
                payload["user_id"] = user_id
            continue
        if key in lead:
            payload[key] = lead[key]
    if not for_insert and lead.get("id"):
        payload["id"] = lead["id"]
    return payload


def is_archived(lead: dict) -> bool:
    return bool(lead.get("archived_at"))


def active_leads(leads: list[dict]) -> list[dict]:
    return [lead for lead in leads if not is_archived(lead)]