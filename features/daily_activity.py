"""Daily activity CSV for external trackers (Summer 2027 Protocol).

Aggregation rules (see module tests):
- Dials: one per prospect call_log row by local start date (parallel lines = multiple rows).
- Conversations: connected live calls with talk duration >= 30s; not voicemail; not AI agent seat.
- Follow-ups: first transition into contact_engaged per prospect per day (status_history).
- Walkthroughs booked: net booked status transitions per prospect per day (booked then unbooked = 0).
"""

from __future__ import annotations

import csv
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from io import StringIO
from zoneinfo import ZoneInfo

from features import org, org_storage
from features._prospects.dial_records import collect_active_dial_records
from features._prospects.dial_archive import DialArchiveStore
from features.prospects import ProspectStore
from shared.dial_policy import DIAL_LOG_LOCAL_TIMEZONE, is_connected_call_log_entry
from shared.infra import utc_now
from shared.vocabulary import CONVERSATION_MIN_SECONDS, NOT_CONNECTED_CALL_ANSWERS

ACTIVITY_SOURCE = "godial"
MAX_ACTIVITY_RANGE_DAYS = 92
ACTIVITY_CSV_HEADER = (
    "date",
    "dials",
    "conversations_30s",
    "followups_added",
    "walkthroughs_booked",
    "scope",
    "rep",
    "source",
    "exported_at",
)

_VOICEMAIL_ANSWERS = frozenset({"voicemail", *NOT_CONNECTED_CALL_ANSWERS})


def activity_timezone_name(settings=None):
    """Default Eastern; override with ACTIVITY_EXPORT_TIMEZONE in account settings when set."""
    raw = ""
    if settings:
        raw = str(settings.get("ACTIVITY_EXPORT_TIMEZONE") or "").strip()
    return raw or DIAL_LOG_LOCAL_TIMEZONE


def _zone(tz_name):
    try:
        return ZoneInfo(tz_name)
    except Exception:
        return ZoneInfo(DIAL_LOG_LOCAL_TIMEZONE)


def _parse_day(text):
    return datetime.strptime(str(text or "").strip(), "%Y-%m-%d").date()


def _iter_days(start: date, end: date):
    day = start
    while day <= end:
        yield day
        day += timedelta(days=1)


def _local_date_prefix(iso_text, tz_name):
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


def _history_moment(iso_text, tz_name):
    try:
        moment = datetime.fromisoformat(str(iso_text or "").replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(_zone(tz_name))


def _is_ai_agent_entry(entry):
    return str((entry or {}).get("dial_source") or "").strip() == "ai_agent"


def counts_as_conversation(entry):
    """Live pickup with >= 30s talk; excludes voicemail and AI agent dials."""
    item = entry or {}
    if _is_ai_agent_entry(item):
        return False
    if not is_connected_call_log_entry(item):
        return False
    answered = str(item.get("answered_by") or "")
    if answered == "voicemail":
        return False
    try:
        duration = int(item.get("duration_seconds") or 0)
    except (TypeError, ValueError):
        duration = 0
    return duration >= CONVERSATION_MIN_SECONDS


def counts_as_dial(record, day_iso, tz_name):
    entry = (record or {}).get("entry") or {}
    if _local_date_prefix(entry.get("started_at") or entry.get("ended_at"), tz_name) != day_iso:
        return False
    lead_id = str((record or {}).get("lead_id") or "").strip()
    if not lead_id:
        return False
    return True


def _followups_for_day(leads, day_iso, tz_name):
    seen = set()
    for lead in leads or []:
        lead_id = lead.get("id")
        if not lead_id:
            continue
        for item in lead.get("status_history") or []:
            if not isinstance(item, dict):
                continue
            if str(item.get("to_status") or "") != "contact_engaged":
                continue
            if str(item.get("from_status") or "") == "contact_engaged":
                continue
            moment = _history_moment(item.get("changed_at"), tz_name)
            if not moment or moment.date().isoformat() != day_iso:
                continue
            seen.add(lead_id)
    return len(seen)


def _walkthroughs_for_day(leads, day_iso, tz_name):
    """Distinct prospects with net booking on this day (booked then unbooked same day = 0)."""
    booked = set()
    removed = set()
    for lead in leads or []:
        lead_id = lead.get("id")
        if not lead_id:
            continue
        for item in lead.get("status_history") or []:
            if not isinstance(item, dict):
                continue
            moment = _history_moment(item.get("changed_at"), tz_name)
            if not moment or moment.date().isoformat() != day_iso:
                continue
            to_s = str(item.get("to_status") or "")
            from_s = str(item.get("from_status") or "")
            if to_s == "booked" and from_s != "booked":
                booked.add(lead_id)
            if from_s == "booked" and to_s != "booked":
                removed.add(lead_id)
    return len(booked - removed)


def aggregate_day(leads, archived_records, day_iso, tz_name):
    dials = 0
    conversations = 0
    rows = collect_active_dial_records(leads, archived_records)
    seen_dial_ids = set()
    for record in rows:
        entry = record.get("entry") or {}
        dial_key = str(entry.get("id") or record.get("id") or "")
        if not counts_as_dial(record, day_iso, tz_name):
            continue
        if dial_key and dial_key in seen_dial_ids:
            continue
        if dial_key:
            seen_dial_ids.add(dial_key)
        dials += 1
        if counts_as_conversation(entry):
            conversations += 1
    return {
        "dials": dials,
        "conversations_30s": conversations,
        "followups_added": _followups_for_day(leads, day_iso, tz_name),
        "walkthroughs_booked": _walkthroughs_for_day(leads, day_iso, tz_name),
    }


def merge_day_totals(parts):
    out = {"dials": 0, "conversations_30s": 0, "followups_added": 0, "walkthroughs_booked": 0}
    for part in parts:
        for key in out:
            out[key] += int(part.get(key) or 0)
    return out


def aggregate_range(leads, archived_records, from_day, to_day, tz_name):
    days = []
    for day in _iter_days(from_day, to_day):
        iso = day.isoformat()
        totals = aggregate_day(leads, archived_records, iso, tz_name)
        days.append({"date": iso, **totals})
    return days


def render_activity_csv(rows, *, scope, rep, exported_at):
    buffer = StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(ACTIVITY_CSV_HEADER)
    stamp = exported_at.isoformat()
    for row in rows:
        writer.writerow([
            row["date"],
            int(row["dials"]),
            int(row["conversations_30s"]),
            int(row["followups_added"]),
            int(row["walkthroughs_booked"]),
            scope,
            rep if scope == "me" else "",
            ACTIVITY_SOURCE,
            stamp,
        ])
    return buffer.getvalue().encode("utf-8")


def activity_filename(from_day, to_day):
    if from_day == to_day:
        return f"godial-activity_{from_day.isoformat()}.csv"
    return f"godial-activity_{from_day.isoformat()}_to_{to_day.isoformat()}.csv"


def build_export_for_account(account, *, from_day, to_day, tz_name, rep_label, exported_at):
    leads = account.crm.snapshot()
    archive = account.dial_archive.snapshot()
    rows = aggregate_range(leads, archive, from_day, to_day, tz_name)
    return render_activity_csv(rows, scope="me", rep=rep_label, exported_at=exported_at)


def build_team_export(runtime, membership, account, *, from_day, to_day, tz_name, exported_at):
    if not org.can_manage_team(membership.get("role")):
        raise PermissionError("Whole-team export is for managers and owners only.")
    client = runtime.client
    org_id = str(membership.get("org_id") or "")
    if client and org_id:
        snapshots = []
        members = org_storage.list_org_members(client, org_id)
        for member in members:
            user_id = str(member.get("user_id") or "")
            if not user_id:
                continue
            crm = ProspectStore(client=client, user_id=user_id)
            store = DialArchiveStore(client=client, user_id=user_id)
            snapshots.append((crm.snapshot(), store.snapshot()))
    else:
        snapshots = [(account.crm.snapshot(), account.dial_archive.snapshot())]
    rows = []
    for day in _iter_days(from_day, to_day):
        iso = day.isoformat()
        parts = [aggregate_day(leads, arch, iso, tz_name) for leads, arch in snapshots]
        rows.append({"date": iso, **merge_day_totals(parts)})
    return render_activity_csv(rows, scope="team", rep="", exported_at=exported_at)


def get_daily_activity(request):
    query = urllib.parse.parse_qs(urllib.parse.urlparse(request.path).query)
    from_raw = (query.get("from") or [""])[0]
    to_raw = (query.get("to") or [""])[0]
    scope = str((query.get("scope") or ["me"])[0]).strip().lower()
    if scope not in ("me", "team"):
        raise ValueError("scope must be me or team")
    from_day = _parse_day(from_raw)
    to_day = _parse_day(to_raw)
    if to_day < from_day:
        raise ValueError("to must be on or after from")
    if (to_day - from_day).days + 1 > MAX_ACTIVITY_RANGE_DAYS:
        raise ValueError(f"Date range cannot exceed {MAX_ACTIVITY_RANGE_DAYS} days")
    settings = request.account.dialer.read_settings()
    tz_name = activity_timezone_name(settings)
    exported_at = utc_now().astimezone(_zone(tz_name))
    membership = getattr(request.account.dialer, "org_membership", None) or {}
    rep = getattr(request.account.dialer, "account_email", None) or getattr(request.account.dialer, "account_user_id", "") or ""
    if scope == "team":
        body = build_team_export(
            request.runtime,
            membership,
            request.account,
            from_day=from_day,
            to_day=to_day,
            tz_name=tz_name,
            exported_at=exported_at,
        )
    else:
        body = build_export_for_account(
            request.account,
            from_day=from_day,
            to_day=to_day,
            tz_name=tz_name,
            rep_label=str(rep),
            exported_at=exported_at,
        )
    filename = activity_filename(from_day, to_day)
    request.send_bytes(200, body, "text/csv; charset=utf-8", {
        "Content-Disposition": f'attachment; filename="{filename}"',
    })


ROUTES = [
    ("GET", "/api/activity/daily", get_daily_activity, "GET reads"),
]