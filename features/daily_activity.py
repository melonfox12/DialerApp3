"""Daily activity log API, CSV export, and aggregation."""

from __future__ import annotations

import csv
import urllib.parse
from io import StringIO

from features import org, org_storage
from features._prospects.dial_records import collect_active_dial_records
from features.prospects import ProspectStore
from features._prospects.dial_archive import DialArchiveStore
from shared.activity_rules import (
    ACTIVITY_CSV_COLUMNS,
    activity_timezone_name,
    aggregate_day,
    aggregate_range,
    day_actions,
    day_has_followup_tracking,
    merge_day_totals,
    parse_day,
    stats_reliable_from,
    iter_days,
)
MAX_ACTIVITY_RANGE_DAYS = 92


def _dial_rows(leads, archived):
    return collect_active_dial_records(leads, archived)


def _events(account):
    store = getattr(account, "activity_events", None)
    if not store:
        return []
    return store.snapshot()


def _materialize(account):
    leads = account.crm.snapshot_for_activity()
    archive = account.dial_archive.snapshot()
    events = _events(account)
    dial_records = _dial_rows(leads, archive)
    return leads, archive, events, dial_records


def render_activity_csv(rows):
    """UTF-8, no BOM, LF, five columns only; oldest first; skip all-zero days."""
    ordered = sorted(rows, key=lambda row: row["date"])
    filtered = [
        row for row in ordered
        if any(int(row.get(k) or 0) for k in ACTIVITY_CSV_COLUMNS[1:])
    ]
    buffer = StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(ACTIVITY_CSV_COLUMNS)
    for row in filtered:
        writer.writerow([
            row["date"],
            int(row["dials"]),
            int(row["conversations_30s"]),
            int(row["followups_added"]),
            int(row["walkthroughs_booked"]),
        ])
    return buffer.getvalue().encode("utf-8")


def activity_filename(from_day, to_day):
    if from_day == to_day:
        return f"godial-activity-{from_day.isoformat()}.csv"
    return f"godial-activity-{from_day.isoformat()}_to_{to_day.isoformat()}.csv"


def build_export_for_account(account, *, from_day, to_day, tz_name):
    leads, archive, events, dial_records = _materialize(account)
    rows = aggregate_range(leads, archive, events, from_day, to_day, tz_name, dial_records=dial_records)
    return render_activity_csv(rows)


def build_team_export(runtime, membership, account, *, from_day, to_day, tz_name):
    if not org.can_manage_team(membership.get("role")):
        raise PermissionError("Whole-team export is for managers and owners only.")
    client = runtime.client
    org_id = str(membership.get("org_id") or "")
    snapshots = []
    if client and org_id:
        for member in org_storage.list_org_members(client, org_id):
            user_id = str(member.get("user_id") or "")
            if not user_id:
                continue
            crm = ProspectStore(client=client, user_id=user_id)
            store_arch = DialArchiveStore(client=client, user_id=user_id)
            from features._prospects.activity_events import SupabaseActivityEventsStore
            events_store = SupabaseActivityEventsStore(client, user_id=user_id)
            leads = crm.snapshot()
            arch = store_arch.snapshot()
            events = events_store.snapshot()
            snapshots.append((leads, arch, events, _dial_rows(leads, arch)))
    else:
        snapshots.append(_materialize(account))
    rows = []
    for day in iter_days(from_day, to_day):
        iso = day.isoformat()
        parts = [
            aggregate_day(leads, arch, events, iso, tz_name, dial_records=dial)
            for leads, arch, events, dial in snapshots
        ]
        merged = {"date": iso, **merge_day_totals(parts)}
        if any(merged[k] for k in ACTIVITY_CSV_COLUMNS[1:]):
            rows.append(merged)
    return render_activity_csv(rows)


def get_activity_days(request):
    query = urllib.parse.parse_qs(urllib.parse.urlparse(request.path).query)
    from_day = parse_day((query.get("from") or [""])[0])
    to_day = parse_day((query.get("to") or [""])[0])
    if to_day < from_day:
        raise ValueError("to must be on or after from")
    if (to_day - from_day).days + 1 > MAX_ACTIVITY_RANGE_DAYS:
        raise ValueError(f"Date range cannot exceed {MAX_ACTIVITY_RANGE_DAYS} days")
    settings = request.account.dialer.read_settings()
    tz_name = activity_timezone_name(settings)
    leads, archive, events, dial_records = _materialize(request.account)
    days = aggregate_range(leads, archive, events, from_day, to_day, tz_name, dial_records=dial_records)
    totals = {key: 0 for key in ACTIVITY_CSV_COLUMNS[1:]}
    for row in days:
        for key in totals:
            totals[key] += int(row.get(key) or 0)
    request.send_json(200, {
        "days": list(reversed(days)),
        "totals": totals,
        "timezone": tz_name,
        "stats_reliable_from": stats_reliable_from().isoformat(),
    })


def get_activity_day_detail(request, day_iso):
    day_iso = urllib.parse.unquote(day_iso or "").strip()
    parse_day(day_iso)
    settings = request.account.dialer.read_settings()
    tz_name = activity_timezone_name(settings)
    leads, archive, events, dial_records = _materialize(request.account)
    summary = aggregate_day(leads, archive, events, day_iso, tz_name, dial_records=dial_records)
    actions = day_actions(leads, archive, events, day_iso, tz_name, dial_records=dial_records)
    request.send_json(200, {
        "date": day_iso,
        "summary": summary,
        "actions": actions,
        "followup_tracking_reliable": day_has_followup_tracking(day_iso),
        "stats_reliable_from": stats_reliable_from().isoformat(),
        "timezone": tz_name,
    })


def get_daily_activity(request):
    query = urllib.parse.parse_qs(urllib.parse.urlparse(request.path).query)
    from_raw = (query.get("from") or [""])[0]
    to_raw = (query.get("to") or [""])[0]
    scope = str((query.get("scope") or ["me"])[0]).strip().lower()
    if scope not in ("me", "team"):
        raise ValueError("scope must be me or team")
    from_day = parse_day(from_raw)
    to_day = parse_day(to_raw)
    if to_day < from_day:
        raise ValueError("to must be on or after from")
    if (to_day - from_day).days + 1 > MAX_ACTIVITY_RANGE_DAYS:
        raise ValueError(f"Date range cannot exceed {MAX_ACTIVITY_RANGE_DAYS} days")
    settings = request.account.dialer.read_settings()
    tz_name = activity_timezone_name(settings)
    membership = getattr(request.account.dialer, "org_membership", None) or {}
    if scope == "team":
        body = build_team_export(
            request.runtime,
            membership,
            request.account,
            from_day=from_day,
            to_day=to_day,
            tz_name=tz_name,
        )
    else:
        body = build_export_for_account(
            request.account,
            from_day=from_day,
            to_day=to_day,
            tz_name=tz_name,
        )
    filename = activity_filename(from_day, to_day)
    request.send_bytes(200, body, "text/csv; charset=utf-8", {
        "Content-Disposition": f'attachment; filename="{filename}"',
    })


def get_activity_day_actions(request, date):
    get_activity_day_detail(request, date)


ROUTES = [
    ("GET", "/api/activity/days", get_activity_days, "GET reads"),
    ("GET", "/api/activity/days/{date}/actions", get_activity_day_actions, "GET reads"),
    ("GET", "/api/activity/daily", get_daily_activity, "GET reads"),
]