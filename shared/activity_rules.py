"""Daily activity log rules (human dials only).

This module is the only source of counting rules for the Daily Activity Log UI,
CSV export, and API. Postgres stores `activity_events` rows; it does not aggregate stats.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from shared.dial_policy import DIAL_LOG_LOCAL_TIMEZONE, is_connected_call_log_entry
from shared.pipeline_lifecycle import SITE_WALK_BOOKED_DISPOSITION, normalize_disposition_key
from shared.vocabulary import CONVERSATION_MIN_SECONDS, NOT_CONNECTED_CALL_ANSWERS, STATS_RELIABLE_FROM_DATE

ACTIVITY_CSV_COLUMNS = (
    "date",
    "dials",
    "conversations_30s",
    "followups_added",
    "walkthroughs_booked",
)

EVENT_CALLBACK_SCHEDULED = "callback_scheduled"
EVENT_WALK_BOOKED = "walk_booked"
EVENT_WALK_RESCHEDULED = "walk_rescheduled"
EVENT_WALK_CANCELLED = "walk_cancelled"
EVENT_WALK_COMPLETED = "walk_completed"

WALK_BOOK_DISPOSITIONS = frozenset({SITE_WALK_BOOKED_DISPOSITION, "booked"})
WALK_SCHEDULE_EXPIRY = timedelta(hours=24)

_BADGE_DIAL = "dial"
_BADGE_CONVERSATION = "conversation"
_BADGE_FOLLOWUP = "followup"
_BADGE_WALK = "walk_booked"


def activity_timezone_name(settings=None):
    raw = ""
    if settings:
        raw = str(settings.get("ACTIVITY_EXPORT_TIMEZONE") or "").strip()
    return raw or DIAL_LOG_LOCAL_TIMEZONE


def _zone(tz_name):
    try:
        return ZoneInfo(tz_name)
    except Exception:
        return ZoneInfo(DIAL_LOG_LOCAL_TIMEZONE)


def stats_reliable_from():
    return STATS_RELIABLE_FROM_DATE


def parse_day(text):
    return datetime.strptime(str(text or "").strip(), "%Y-%m-%d").date()


def iter_days(start: date, end: date):
    day = start
    while day <= end:
        yield day
        day += timedelta(days=1)


def local_date_prefix(iso_text, tz_name):
    if not str(iso_text or "").strip():
        return ""
    try:
        moment = datetime.fromisoformat(str(iso_text).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        text = str(iso_text)
        return text[:10] if len(text) >= 10 else ""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(_zone(tz_name)).date().isoformat()


def moment_in_tz(iso_text, tz_name):
    try:
        moment = datetime.fromisoformat(str(iso_text or "").replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(_zone(tz_name))


def is_human_dial_entry(entry):
    item = entry or {}
    return str(item.get("dial_source") or "human").strip() != "ai_agent"


def effective_disposition_on_entry(entry, lead):
    disp = str((entry or {}).get("disposition") or "").strip()
    if disp:
        return normalize_disposition_key(disp)
    log = lead.get("call_log") or []
    if not log:
        return ""
    latest = max(log, key=lambda row: str(row.get("started_at") or ""))
    if latest.get("id") == (entry or {}).get("id"):
        return normalize_disposition_key(lead.get("last_call_disposition"))
    return ""


def counts_as_conversation(entry):
    item = entry or {}
    if not is_human_dial_entry(item):
        return False
    if not is_connected_call_log_entry(item):
        return False
    answered = str(item.get("answered_by") or "")
    if answered == "voicemail" or answered in NOT_CONNECTED_CALL_ANSWERS:
        return False
    try:
        duration = int(item.get("duration_seconds") or 0)
    except (TypeError, ValueError):
        duration = 0
    return duration >= CONVERSATION_MIN_SECONDS


def filter_human_dial_records(records):
    out = []
    for record in records or []:
        entry = record.get("entry") or {}
        if not is_human_dial_entry(entry):
            continue
        lead_id = str(record.get("lead_id") or "").strip()
        if not lead_id:
            continue
        out.append(record)
    return out


def _event_counts(event):
    return bool(event.get("counts_for_stats"))


def _parse_moment(iso_text):
    try:
        moment = datetime.fromisoformat(str(iso_text or "").replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment


def _walk_scheduled_moment(event):
    item = event or {}
    scheduled = _parse_moment(item.get("scheduled_until"))
    if scheduled:
        return scheduled
    return _parse_moment(item.get("occurred_at"))


def prospect_has_active_walk(events, *, before_iso=None, at_iso=None):
    """Active walk until cancelled/completed or 24h after its scheduled walk time."""
    active = False
    walk_due = None
    items = sorted(events or [], key=lambda row: str(row.get("occurred_at") or ""))
    for item in items:
        at = str(item.get("occurred_at") or "")
        if before_iso and at > before_iso:
            break
        kind = str(item.get("kind") or "")
        if kind == EVENT_WALK_BOOKED and _event_counts(item):
            active = True
            walk_due = _walk_scheduled_moment(item)
        elif kind == EVENT_WALK_RESCHEDULED:
            if active:
                walk_due = _walk_scheduled_moment(item)
        elif kind in (EVENT_WALK_CANCELLED, EVENT_WALK_COMPLETED):
            active = False
            walk_due = None
    if not active:
        return False
    check_at = _parse_moment(at_iso or before_iso)
    if check_at and walk_due and check_at > walk_due + WALK_SCHEDULE_EXPIRY:
        return False
    return True


def backfill_walk_events(leads, tz_name):
    """Synthetic walk_booked rows from booked_at / status_history (no follow-up fabrication)."""
    events = []
    for lead in leads or []:
        lead_id = lead.get("id")
        if not lead_id:
            continue
        booked_at = str(lead.get("booked_at") or "").strip()
        from_history = None
        for item in lead.get("status_history") or []:
            if not isinstance(item, dict):
                continue
            to_disp = normalize_disposition_key(item.get("disposition") or "")
            if str(item.get("to_status") or "") == "booked" or to_disp in WALK_BOOK_DISPOSITIONS:
                if str(item.get("from_status") or "") != "booked":
                    from_history = str(item.get("changed_at") or "")
                    break
        occurred = booked_at or from_history
        if not occurred:
            continue
        events.append({
            "id": f"backfill-walk:{lead_id}",
            "prospect_id": lead_id,
            "kind": EVENT_WALK_BOOKED,
            "occurred_at": occurred,
            "counts_for_stats": True,
            "disposition": SITE_WALK_BOOKED_DISPOSITION,
            "source": "backfill",
        })
    return events


def merge_events(stored_events, backfill_events):
    """Prefer stored events per prospect; backfill only when no stored walk for that prospect."""
    stored_walk_prospects = {
        str(row.get("prospect_id") or "")
        for row in (stored_events or [])
        if str(row.get("kind") or "") in (EVENT_WALK_BOOKED, EVENT_WALK_RESCHEDULED)
    }
    merged = [dict(row) for row in (stored_events or [])]
    for row in backfill_events or []:
        pid = str(row.get("prospect_id") or "")
        if pid and pid not in stored_walk_prospects:
            merged.append(dict(row))
    return merged


def followup_events_for_range(events, from_day, to_day, tz_name):
    reliable = stats_reliable_from()
    out = []
    for row in events or []:
        if str(row.get("kind") or "") != EVENT_CALLBACK_SCHEDULED:
            continue
        moment = moment_in_tz(row.get("occurred_at"), tz_name)
        if not moment:
            continue
        if moment.date() < reliable:
            continue
        day = moment.date()
        if day < from_day or day > to_day:
            continue
        if not _event_counts(row):
            continue
        out.append(row)
    return out


def walk_count_events(events, from_day, to_day, tz_name):
    counted = []
    for row in events or []:
        if str(row.get("kind") or "") != EVENT_WALK_BOOKED:
            continue
        if not _event_counts(row):
            continue
        moment = moment_in_tz(row.get("occurred_at"), tz_name)
        if not moment:
            continue
        day = moment.date()
        if day < from_day or day > to_day:
            continue
        counted.append(row)
    return counted


def aggregate_day(leads, archived_records, events, day_iso, tz_name, *, dial_records=None):
    records = filter_human_dial_records(dial_records)
    dials = 0
    conversations = 0
    day_date = parse_day(day_iso)
    for record in records:
        entry = record.get("entry") or {}
        if local_date_prefix(entry.get("started_at") or entry.get("ended_at"), tz_name) != day_iso:
            continue
        dials += 1
        if counts_as_conversation(entry):
            conversations += 1

    all_events = merge_events(events, backfill_walk_events(leads, tz_name))
    followups = len([
        row for row in followup_events_for_range(all_events, day_date, day_date, tz_name)
        if local_date_prefix(row.get("occurred_at"), tz_name) == day_iso
    ])
    walks = len([
        row for row in walk_count_events(all_events, day_date, day_date, tz_name)
        if local_date_prefix(row.get("occurred_at"), tz_name) == day_iso
    ])
    return {
        "date": day_iso,
        "dials": dials,
        "conversations_30s": conversations,
        "followups_added": followups,
        "walkthroughs_booked": walks,
    }


def aggregate_range(leads, archived_records, events, from_day, to_day, tz_name, *, dial_records=None):
    all_events = merge_events(events, backfill_walk_events(leads, tz_name))
    days = []
    for day in iter_days(from_day, to_day):
        iso = day.isoformat()
        totals = aggregate_day(leads, archived_records, all_events, iso, tz_name, dial_records=dial_records)
        if any(totals[k] for k in ("dials", "conversations_30s", "followups_added", "walkthroughs_booked")):
            days.append(totals)
    return days


def aggregate_range_all_days(leads, archived_records, events, from_day, to_day, tz_name, *, dial_records=None):
    """One row per day in range (for parity tests)."""
    all_events = merge_events(events, backfill_walk_events(leads, tz_name))
    return [
        aggregate_day(leads, archived_records, all_events, day.isoformat(), tz_name, dial_records=dial_records)
        for day in iter_days(from_day, to_day)
    ]


def _lead_lookup(leads, archived_records):
    by_id = {str(lead.get("id") or ""): lead for lead in leads or [] if lead.get("id")}
    for record in archived_records or []:
        lid = str(record.get("lead_id") or "")
        if lid and lid not in by_id:
            by_id[lid] = {
                "id": lid,
                "contact_name": record.get("name") or "",
                "company": record.get("business") or "",
                "call_log": [],
                "last_call_disposition": "",
            }
    return by_id


def disposition_label(disp):
    key = normalize_disposition_key(disp)
    if key == SITE_WALK_BOOKED_DISPOSITION:
        return "Site walk booked"
    if key == "callback":
        return "Callback"
    if key == "no_answer":
        return "No answer"
    if key == "follow_up":
        return "Follow up"
    return key.replace("_", " ").title() if key else ""


def day_actions(leads, archived_records, events, day_iso, tz_name, *, dial_records=None):
    """Rows behind one day's stats, time-ordered."""
    records = filter_human_dial_records(dial_records)
    leads_by_id = _lead_lookup(leads, archived_records)
    all_events = merge_events(events, backfill_walk_events(leads, tz_name))
    day_date = parse_day(day_iso)
    rows = []

    for record in records:
        entry = record.get("entry") or {}
        if local_date_prefix(entry.get("started_at") or entry.get("ended_at"), tz_name) != day_iso:
            continue
        lead_id = str(record.get("lead_id") or "")
        lead = leads_by_id.get(lead_id) or {}
        disp = effective_disposition_on_entry(entry, lead)
        badges = [_BADGE_DIAL]
        if counts_as_conversation(entry):
            badges.append(_BADGE_CONVERSATION)
        if disp in WALK_BOOK_DISPOSITIONS:
            badges.append(_BADGE_WALK)
        at = entry.get("started_at") or entry.get("ended_at") or ""
        rows.append({
            "sort_at": at,
            "time_iso": at,
            "lead_id": lead_id,
            "lead_name": record.get("name") or lead.get("contact_name") or "",
            "lead_company": record.get("business") or lead.get("company") or "",
            "action": "call",
            "disposition": disp,
            "disposition_label": disposition_label(disp),
            "talk_seconds": int(entry.get("duration_seconds") or 0),
            "badges": badges,
        })

    for row in followup_events_for_range(all_events, day_date, day_date, tz_name):
        if local_date_prefix(row.get("occurred_at"), tz_name) != day_iso:
            continue
        lead_id = str(row.get("prospect_id") or "")
        lead = leads_by_id.get(lead_id) or {}
        rows.append({
            "sort_at": row.get("occurred_at") or "",
            "time_iso": row.get("occurred_at") or "",
            "lead_id": lead_id,
            "lead_name": lead.get("contact_name") or "",
            "lead_company": lead.get("company") or "",
            "action": "callback_scheduled",
            "disposition": "callback",
            "disposition_label": disposition_label("callback"),
            "talk_seconds": None,
            "badges": [_BADGE_FOLLOWUP],
        })

    for row in walk_count_events(all_events, day_date, day_date, tz_name):
        if local_date_prefix(row.get("occurred_at"), tz_name) != day_iso:
            continue
        lead_id = str(row.get("prospect_id") or "")
        lead = leads_by_id.get(lead_id) or {}
        disp = normalize_disposition_key(row.get("disposition") or SITE_WALK_BOOKED_DISPOSITION)
        if any(
            item.get("lead_id") == lead_id
            and _BADGE_WALK in (item.get("badges") or [])
            for item in rows
            if item.get("action") == "call"
            and local_date_prefix(item.get("time_iso"), tz_name) == day_iso
        ):
            continue
        rows.append({
            "sort_at": row.get("occurred_at") or "",
            "time_iso": row.get("occurred_at") or "",
            "lead_id": lead_id,
            "lead_name": lead.get("contact_name") or "",
            "lead_company": lead.get("company") or "",
            "action": "walk_booked",
            "disposition": disp,
            "disposition_label": disposition_label(disp),
            "talk_seconds": None,
            "badges": [_BADGE_WALK],
        })

    rows.sort(key=lambda item: str(item.get("sort_at") or ""))
    return rows


def merge_day_totals(parts):
    out = {key: 0 for key in ACTIVITY_CSV_COLUMNS[1:]}
    for part in parts:
        for key in out:
            out[key] += int(part.get(key) or 0)
    return out


def day_has_followup_tracking(day_iso):
    try:
        day = parse_day(day_iso)
    except ValueError:
        return True
    return day >= stats_reliable_from()