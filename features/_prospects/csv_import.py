"""CSV import and manual prospect construction for the normalized prospect schema."""

import csv
import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from io import StringIO

from shared.infra import utc_now
from shared.prospect_schema import (
    IMPORT_FIELDS_KEY,
    LEAD_TIERS,
    display_name,
    ensure_core_lead_fields,
    import_field_slug,
    map_csv_header,
    merge_import_column_catalog,
    normalize_header,
)
from shared.prospect_tags import apply_tag_field, map_tag_csv_header
from shared.pipeline_lifecycle import (
    DEFAULT_PIPELINE_STATUS,
    is_pipeline_status_column_header,
    parse_pipeline_status_import,
)
from shared.vocabulary import (
    NO_ANSWER_COOLDOWN_HOURS,
    TIMEZONE_ALIASES,
    UTC_OFFSET_ZONES,
    parse_prospect_status,
)

SCIENTIFIC_NUMBER = re.compile(r"^(\d)(?:\.(\d+))?[eE]\+?(\d+)$")
TIMEZONE_ABBREVIATION = re.compile(r"\b(e[sd]t|c[sd]t|m[sd]t|p[sd]t|akst|akdt|hst)\b", re.I)


def _phone(value):
    text = str(value or "").strip()
    text = re.sub(r"^(?:tel|phone|mobile|cell)\s*:\s*", "", text, flags=re.I)
    text = re.sub(r"\s*(?:ext\.?|extension|x|#)\s*\d{1,6}\s*$", "", text, flags=re.I)
    scientific = SCIENTIFIC_NUMBER.match(text)
    if scientific:
        if len(scientific.group(1) + (scientific.group(2) or "")) < int(scientific.group(3)) + 1:
            return None
        try:
            text = str(int(Decimal(text)))
        except (InvalidOperation, OverflowError):
            return None
    elif re.fullmatch(r"\d+\.0+", text):
        text = text.split(".", 1)[0]
    if not re.fullmatch(r"\+?[\d\s().\-]+", text):
        return None
    digits = re.sub(r"\D", "", text)
    if text.startswith("00"):
        return "+" + digits[2:] if 8 <= len(digits) - 2 <= 15 else None
    if text.startswith("+") and 8 <= len(digits) <= 15:
        return "+" + digits
    if len(digits) == 10:
        return "+1" + digits
    if len(digits) == 11 and digits.startswith("1"):
        return "+" + digits
    return None


def _timezone(value):
    text = str(value or "").strip()
    if not text:
        return None
    lower = text.lower()
    alias = TIMEZONE_ALIASES.get(lower) or TIMEZONE_ALIASES.get(lower.replace(" ", "_"))
    if alias:
        return alias
    for word, zone in (
        ("eastern", "Eastern"), ("central", "Central"), ("mountain", "Mountain"),
        ("pacific", "Pacific"), ("alaska", "Alaska"), ("hawaii", "Hawaii"),
    ):
        if word in lower:
            return zone
    abbrev = TIMEZONE_ABBREVIATION.search(lower)
    if abbrev:
        zone = TIMEZONE_ALIASES.get(abbrev.group(1))
        if zone:
            return zone
    if "utc" in lower or "gmt" in lower or re.fullmatch(r"[+-]\d{1,2}(:?\d{2})?", text):
        offset = re.search(r"([+-])\s?(\d{1,2})(?::?\d{2})?", text)
        if offset:
            hours = (-1 if offset.group(1) == "-" else 1) * int(offset.group(2))
            zone = UTC_OFFSET_ZONES.get(hours)
            if zone:
                return zone
    return text


def _text(value, *, limit=500):
    text = str(value if value is not None else "").strip()
    if len(text) > limit:
        raise ValueError("Field value is too long.")
    return text


def _state_code(value):
    text = _text(value, limit=8).upper()
    if not text:
        return ""
    if len(text) == 2 and text.isalpha():
        return text
    return text[:2] if len(text) >= 2 else text


def _tier(value):
    text = str(value or "").strip().upper()
    return text if text in LEAD_TIERS else "C"


def _score(value):
    text = str(value if value is not None else "").strip().replace(",", "")
    if not text:
        return None
    try:
        number = Decimal(text)
    except InvalidOperation:
        return None
    if not number.is_finite():
        return None
    return float(number)


def _date(value):
    text = str(value or "").strip()
    if not text:
        return None
    if len(text) >= 10 and text[4] == "-" and text[7] == "-":
        try:
            return date.fromisoformat(text[:10])
        except ValueError:
            pass
    match = re.search(r"(\d{4})-(\d{2})-(\d{2})", text)
    if match:
        try:
            return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        except ValueError:
            return None
    return None


def _choose_dialect(text):
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        return csv.excel
    first = next((line for line in sample.splitlines() if line.strip()), "")
    if first.count(dialect.delimiter) == 0 and first.count(",") > 0:
        return csv.excel
    # Sniffer often sets doublequote=False; that breaks RFC 4180 rows (commas / "" inside quotes).
    if dialect.delimiter == ",":
        return csv.excel
    return dialect


def _read_csv(data):
    if isinstance(data, str):
        text = data
    else:
        payload = bytes(data).replace(b"\x00", b"")
        text = None
        for encoding in ("utf-8-sig", "utf-16", "cp1252"):
            try:
                text = payload.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            text = payload.decode("latin-1")
    text = text.replace("\x00", "").strip()
    if not text:
        return []
    dialect = _choose_dialect(text)
    return [[cell.strip() for cell in row] for row in csv.reader(StringIO(text), dialect) if any(cell.strip() for cell in row)]


def _blank_lead():
    return {
        "company": "",
        "contact_name": "",
        "decision_maker": "",
        "decision_maker_title": "",
        "phone": "",
        "direct_line": "",
        "alt_phone": None,
        "project_name": "",
        "expected_turnover_date": None,
        "scope_notes": "",
        "email": "",
        "street": "",
        "city": "",
        "state": "",
        "zip": "",
        "town": "",
        "lead_tier": "C",
        "buyer_type": "",
        "lead_score": None,
        "score_reasons": "",
        "signal": "",
        "signal_date": None,
        "now_open_or_moved": "",
        "category": "",
        "property_type": "",
        "hygiene_focus": "",
        "website": "",
        "county": "",
        "providers_listed": "",
        "source": "",
        "source_file": "",
        "property_verdict": "",
        "residential_check": "",
        "remote_or_mobile": "",
        "shared_address": None,
        "suite_in_address": None,
        "status": "new",
        "scheduled_until": None,
        "timezone": "Unknown",
        "transcript": [],
        "call_log": [],
        "pipeline_step": None,
        "pipeline_step_entered_at": None,
        "pipeline_status": DEFAULT_PIPELINE_STATUS,
        "pipeline_status_updated_at": None,
        "pipeline_history": [],
        "status_history": [],
        "booked_at": None,
        "passed_at": None,
        "agent_reserved_name": "",
        "agent_reserved_id": "",
        "archived_at": None,
        "next_action": "",
        "next_action_date": None,
        "next_action_time": None,
        "next_action_set_manually": False,
        IMPORT_FIELDS_KEY: {},
        "fields": {},
    }


def _assign_field(lead, field, value):
    if field in ("phone", "direct_line"):
        phone = _phone(value)
        if not phone:
            return
        if field == "direct_line":
            lead["direct_line"] = phone
            return
        if phone and not lead.get("phone"):
            lead["phone"] = phone
        elif phone and lead.get("phone") and phone != lead["phone"] and not lead.get("alt_phone"):
            lead["alt_phone"] = phone
        return
    if field in ("expected_turnover_date", "next_action_date"):
        parsed = _date(value)
        if parsed:
            lead[field] = parsed.isoformat()
        elif str(value or "").strip() == "":
            lead[field] = None
        if field == "next_action_date" and lead.get(field):
            lead["next_action_set_manually"] = True
        return
    if field == "next_action":
        lead["next_action"] = _text(value, limit=500)
        return
    if field == "website":
        text = _text(value, limit=500)
        if text and not lead.get("website"):
            lead["website"] = text
        return
    if field == "lead_score":
        score = _score(value)
        if score is not None and lead.get("lead_score") is None:
            lead["lead_score"] = score
        return
    if field in ("lead_tier", "town", "buyer_type"):
        apply_tag_field(lead, field, value)
        return
    if field == "signal_date":
        parsed = _date(value)
        if parsed:
            lead["signal_date"] = parsed.isoformat()
        return
    if field == "state":
        lead["state"] = _state_code(value)
        return
    if field == "timezone":
        zone = _timezone(value)
        if zone:
            lead["timezone"] = zone
        return
    if field in ("shared_address", "suite_in_address"):
        lead[field] = _coerce_bool_field(value)
        return
    if field in lead:
        limit = 500
        if field in ("score_reasons", "scope_notes"):
            limit = 2000
        lead[field] = _text(value, limit=limit)


def _manual_transcript(value):
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return [dict(item) for item in value]
    text = _text(value, limit=2000)
    if not text:
        return []
    return [{
        "id": "",
        "timestamp": utc_now().isoformat(),
        "speaker": "Prospect",
        "text": text,
    }]


def _coerce_bool_field(value):
    if value is None or value == "":
        return None
    text = str(value).strip().lower()
    if text in ("1", "true", "yes", "y"):
        return True
    if text in ("0", "false", "no", "n"):
        return False
    return None


def _store_import_extra(lead, header, value, catalog_entries):
    text = str(value if value is not None else "").strip()
    if not text:
        return
    label = str(header or "").strip()
    if not label:
        return
    slug = import_field_slug(label)
    extra = lead.setdefault(IMPORT_FIELDS_KEY, {})
    if not isinstance(extra, dict):
        extra = {}
        lead[IMPORT_FIELDS_KEY] = extra
    extra[slug] = _text(value, limit=2000)
    catalog_entries[slug] = label


def parse_csv(data, known_phones=()):
    rows = _read_csv(data)
    if not rows:
        return [], {
            "duplicates": 0,
            "skipped": 0,
            "columns": [],
            "extra_columns": [],
            "total": 0,
            "added": 0,
        }
    headers = rows[0]
    records = rows[1:]
    columns = [str(h).strip() for h in headers]
    mapped = []
    for header in headers:
        if is_pipeline_status_column_header(header):
            mapped.append("__pipeline__")
            continue
        field = map_tag_csv_header(header) or map_csv_header(header)
        mapped.append(field)

    pipeline_col = None
    for index, header in enumerate(headers):
        if is_pipeline_status_column_header(header):
            pipeline_col = index
            break

    seen = set(known_phones)
    leads = []
    duplicates = skipped = 0
    pipeline_status_counts = {}
    pipeline_defaulted = 0
    catalog_entries = {}
    for row in records:
        lead = _blank_lead()
        score_fallback = None
        for index, cell in enumerate(row):
            if not str(cell).strip():
                continue
            field = mapped[index] if index < len(mapped) else None
            header = headers[index] if index < len(headers) else ""
            if field == "__pipeline__":
                continue
            if field == "__score_fallback__":
                score_fallback = cell
                continue
            if field:
                _assign_field(lead, field, cell)
                continue
            _store_import_extra(lead, header, cell, catalog_entries)
        if lead.get("lead_score") is None and score_fallback is not None:
            _assign_field(lead, "lead_score", score_fallback)
        phone = lead.get("phone")
        if not phone:
            skipped += 1
            continue
        if phone in seen:
            duplicates += 1
            continue
        seen.add(phone)
        if not lead.get("company"):
            lead["company"] = display_name(lead) if lead.get("contact_name") else phone
        if not lead.get("contact_name"):
            lead["contact_name"] = lead["company"]
        raw_pipeline = row[pipeline_col] if pipeline_col is not None and pipeline_col < len(row) else None
        parsed_status = parse_pipeline_status_import(raw_pipeline) if pipeline_col is not None else None
        if pipeline_col is None or (str(raw_pipeline or "").strip() and parsed_status is None):
            lead["pipeline_status"] = DEFAULT_PIPELINE_STATUS
            pipeline_defaulted += 1
        elif parsed_status:
            lead["pipeline_status"] = parsed_status
        else:
            lead["pipeline_status"] = DEFAULT_PIPELINE_STATUS
            pipeline_defaulted += 1
        lead["pipeline_step"] = lead["pipeline_status"]
        from shared.next_action import apply_next_action_defaults

        apply_next_action_defaults(lead, lead["pipeline_status"], {})
        ensure_core_lead_fields(lead)
        pipeline_status_counts[lead["pipeline_status"]] = pipeline_status_counts.get(lead["pipeline_status"], 0) + 1
        leads.append(lead)
    extra_columns = [{"key": key, "label": catalog_entries[key]} for key in sorted(catalog_entries)]
    return leads, {
        "duplicates": duplicates,
        "skipped": skipped,
        "columns": columns,
        "extra_columns": extra_columns,
        "added": 0,
        "total": 0,
        "pipeline_status_counts": pipeline_status_counts,
        "pipeline_status_defaulted": pipeline_defaulted,
    }


def build_manual_lead(payload, known_phones=()):
    if not isinstance(payload, dict):
        raise ValueError("Prospect details must be an object.")
    lead = _blank_lead()
    allowed = set(_blank_lead().keys()) - {"status", "scheduled_until", "transcript", "call_log"}
    for key in allowed:
        if key in payload:
            _assign_field(lead, key, payload[key])
    phone = _phone(payload.get("phone"))
    if not phone:
        raise ValueError("Enter a valid phone number.")
    if phone in set(known_phones):
        raise ValueError("A prospect with that phone number already exists.")
    lead["phone"] = phone
    status = parse_prospect_status(str(payload.get("status") or "new").strip() or "new")
    from shared.vocabulary import STATUS_KEYS
    if status not in STATUS_KEYS:
        raise ValueError("Unknown prospect status.")
    lead["status"] = status
    lead["timezone"] = _timezone(payload.get("timezone")) or "Unknown"
    if not lead.get("company"):
        lead["company"] = _text(payload.get("company") or display_name(lead), limit=200)
    if not lead.get("contact_name"):
        lead["contact_name"] = _text(payload.get("contact_name") or lead["company"], limit=200)
    if status == "dialed":
        lead["scheduled_until"] = (utc_now() + timedelta(hours=NO_ANSWER_COOLDOWN_HOURS)).isoformat()
    if status == "booked":
        lead["booked_at"] = utc_now().isoformat()
    if "transcript" in payload:
        lead["transcript"] = _manual_transcript(payload.get("transcript"))
    extra_catalog = {}
    from shared.prospect_schema import PROSPECT_DB_COLUMNS

    known = set(PROSPECT_DB_COLUMNS) | set(_blank_lead().keys()) | {"id", "transcript", "status"}
    for key, value in payload.items():
        if key in known or value in (None, ""):
            continue
        _store_import_extra(lead, str(key), value, extra_catalog)
    ensure_core_lead_fields(lead)
    if extra_catalog:
        lead["_import_extra_columns"] = [
            {"key": slug, "label": extra_catalog[slug]} for slug in sorted(extra_catalog)
        ]
    return lead


def update_lead_fields(lead, payload, known_phones=()):
    if not isinstance(payload, dict):
        raise ValueError("Prospect details must be an object.")
    changed = False
    if "phone" in payload:
        phone = _phone(payload.get("phone"))
        if not phone:
            raise ValueError("Enter a valid phone number.")
        if phone in set(known_phones):
            raise ValueError("A prospect with that phone number already exists.")
        if phone != lead.get("phone"):
            lead["phone"] = phone
            changed = True
    from shared.prospect_schema import PROSPECT_DB_COLUMNS

    allowed = set(PROSPECT_DB_COLUMNS) - {
        "id",
        "user_id",
        "created_at",
        "updated_at",
        "status",
        "call_log",
        "transcript",
        "pipeline_history",
        "status_history",
    }
    if "import_fields" in payload and isinstance(payload.get("import_fields"), dict):
        extra = lead.setdefault(IMPORT_FIELDS_KEY, {})
        if not isinstance(extra, dict):
            extra = {}
            lead[IMPORT_FIELDS_KEY] = extra
        for slug, value in payload["import_fields"].items():
            key_slug = import_field_slug(str(slug))
            if not key_slug:
                continue
            before = extra.get(key_slug)
            extra[key_slug] = _text(value, limit=2000)
            if extra.get(key_slug) != before:
                changed = True

    for key, value in payload.items():
        if key in ("phone", "id", "import_fields"):
            continue
        if key.startswith("import."):
            slug = import_field_slug(key.removeprefix("import."))
            extra = lead.setdefault(IMPORT_FIELDS_KEY, {})
            if not isinstance(extra, dict):
                extra = {}
                lead[IMPORT_FIELDS_KEY] = extra
            before = extra.get(slug)
            extra[slug] = _text(value, limit=2000)
            if extra.get(slug) != before:
                changed = True
            continue
        if key not in allowed:
            continue
        before = lead.get(key)
        _assign_field(lead, key, value)
        if lead.get(key) != before:
            changed = True
    if not changed and "phone" not in payload:
        raise ValueError("No prospect fields to update.")
    return lead


# Legacy no-ops removed from CRM (import hooks).
def apply_pitch_segment_from_fields(lead):
    return False


def apply_business_type_default_to_lead(lead):
    return False