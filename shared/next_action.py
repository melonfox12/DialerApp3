"""Next-action text and due dates for pipeline_status (America/New_York business rules)."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from shared.infra import utc_now
from shared.pipeline_lifecycle import DEFAULT_PIPELINE_STATUS, PIPELINE_STATUS_KEYS

BUSINESS_TZ = ZoneInfo("America/New_York")
AFTER_HOURS_CUTOFF = time(18, 0)
NEXT_BUSINESS_MORNING = time(9, 0)
DEFAULT_PAYMENT_TERMS_DAYS = 30

NEXT_ACTION_TEXT = {
    "lead": "Book the site walk",
    "site_walk_booked": "Do the walk and write scope notes on the card",
    "estimating": "Send quote",
    "quote_sent": "Follow up on quote",
    "contract_deposit": "Check crew availability, then send subcontract and deposit invoice",
    "schedule_mobilize": "Give crew lead the work order with scope notes",
    "clean": "Pre-inspect before the super's walk",
    "inspect": "Send invoice with lien waiver, COI and sign-off",
    "invoice_paid": "Collect payment",
    "follow_up": "Send thank-you, review request and next-project question",
}


def _eastern_now() -> datetime:
    return utc_now().astimezone(BUSINESS_TZ)


def _is_weekend(day: date) -> bool:
    return day.weekday() >= 5


def _next_business_day(day: date) -> date:
    nxt = day + timedelta(days=1)
    while _is_weekend(nxt):
        nxt += timedelta(days=1)
    return nxt


def add_business_days(start: date, count: int) -> date:
    if count <= 0:
        return start
    cur = start
    added = 0
    while added < count:
        cur += timedelta(days=1)
        if not _is_weekend(cur):
            added += 1
    return cur


def subtract_business_days(start: date, count: int) -> date:
    if count <= 0:
        return start
    cur = start
    removed = 0
    while removed < count:
        cur -= timedelta(days=1)
        if not _is_weekend(cur):
            removed += 1
    return cur


def apply_after_hours_rule(dt: datetime) -> datetime:
    """If due is after 6 PM or on a weekend, move to 9 AM next business day."""
    local = dt.astimezone(BUSINESS_TZ)
    if _is_weekend(local.date()) or local.timetz() > AFTER_HOURS_CUTOFF:
        target_day = local.date()
        if _is_weekend(target_day) or local.timetz() > AFTER_HOURS_CUTOFF:
            target_day = _next_business_day(target_day if not _is_weekend(local.date()) else local.date())
            if local.timetz() <= AFTER_HOURS_CUTOFF and not _is_weekend(local.date()):
                target_day = _next_business_day(local.date())
        return datetime.combine(target_day, NEXT_BUSINESS_MORNING, tzinfo=BUSINESS_TZ)
    return local


def _parse_iso_dt(text: str | None) -> datetime | None:
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(str(text))
        if dt.tzinfo is None:
            return dt.replace(tzinfo=BUSINESS_TZ)
        return dt
    except (TypeError, ValueError):
        return None


def _split_due(dt: datetime | None) -> tuple[date | None, time | None]:
    if dt is None:
        return None, None
    local = dt.astimezone(BUSINESS_TZ)
    t = local.timetz().replace(tzinfo=None)
    if t.hour == 0 and t.minute == 0 and t.second == 0:
        return local.date(), None
    return local.date(), t


def _due_from_fields(d: date | None, t: time | None) -> datetime | None:
    if d is None:
        return None
    if t is None:
        return datetime.combine(d, time(0, 0), tzinfo=BUSINESS_TZ)
    return datetime.combine(d, t, tzinfo=BUSINESS_TZ)


def set_next_action_fields(
    lead: dict,
    *,
    action: str,
    due: datetime | None = None,
    set_manually: bool = False,
    date_only: bool = False,
):
    lead["next_action"] = action
    if due is None:
        lead["next_action_date"] = None
        lead["next_action_time"] = None
    else:
        due_local = apply_after_hours_rule(due)
        d, t = _split_due(due_local)
        lead["next_action_date"] = d.isoformat() if d else None
        if date_only or not t or (t.hour == 0 and t.minute == 0):
            lead["next_action_time"] = None
        else:
            lead["next_action_time"] = t.isoformat(timespec="minutes")
    lead["next_action_set_manually"] = bool(set_manually)


def future_callback_blocks_no_answer(lead: dict, now: datetime | None = None) -> bool:
    """True when an explicit callback due is still in the future."""
    now = now or utc_now()
    due = _due_from_fields(
        date.fromisoformat(lead["next_action_date"]) if lead.get("next_action_date") else None,
        time.fromisoformat(lead["next_action_time"]) if lead.get("next_action_time") else None,
    )
    if not due or not lead.get("next_action_set_manually"):
        return False
    return due > now.astimezone(BUSINESS_TZ) if due.tzinfo else due > now


def apply_next_action_defaults(lead: dict, new_status: str, user_input: dict | None = None):
    """Compute next action for a pipeline status change or dialer-driven update."""
    status = str(new_status or DEFAULT_PIPELINE_STATUS).strip()
    if status not in PIPELINE_STATUS_KEYS:
        status = DEFAULT_PIPELINE_STATUS
    user_input = user_input or {}
    action = str(user_input.get("next_action") or NEXT_ACTION_TEXT.get(status, NEXT_ACTION_TEXT["lead"]))

    if user_input.get("next_action_date") is not None or user_input.get("scheduled_until"):
        manual = True
    else:
        manual = bool(user_input.get("set_manually"))

    now = _eastern_now()
    today = now.date()

    due: datetime | None = None
    date_only = False

    if status == "lead":
        if user_input.get("scheduled_until"):
            due = _parse_iso_dt(user_input["scheduled_until"])
        elif user_input.get("no_answer_at"):
            hours = int(user_input.get("cooldown_hours", 4))
            base = _parse_iso_dt(user_input["no_answer_at"]) or now
            due = base + timedelta(hours=hours)
        elif user_input.get("connected_other"):
            due = datetime.combine(add_business_days(today, 3), time(0, 0), tzinfo=BUSINESS_TZ)
            date_only = True
        else:
            due = datetime.combine(today, time(0, 0), tzinfo=BUSINESS_TZ)
            date_only = True
    elif status == "site_walk_booked":
        walk = user_input.get("site_walk_at") or lead.get("site_walk_at")
        due = _parse_iso_dt(walk)
    elif status == "estimating":
        completed = user_input.get("site_walk_completed_at") or lead.get("site_walk_completed_at")
        base = _parse_iso_dt(completed) or now
        due = base + timedelta(hours=4)
    elif status == "quote_sent":
        if user_input.get("followed_up"):
            sent = _parse_iso_dt(lead.get("quote_sent_at")) or now
            due = datetime.combine(add_business_days(sent.astimezone(BUSINESS_TZ).date(), 3), time(0, 0), tzinfo=BUSINESS_TZ)
            date_only = True
        else:
            sent = _parse_iso_dt(user_input.get("quote_sent_at") or lead.get("quote_sent_at")) or now
            due = datetime.combine(add_business_days(sent.astimezone(BUSINESS_TZ).date(), 3), time(0, 0), tzinfo=BUSINESS_TZ)
            date_only = True
    elif status == "contract_deposit":
        due = datetime.combine(today, time(0, 0), tzinfo=BUSINESS_TZ)
        date_only = True
    elif status == "schedule_mobilize":
        start = user_input.get("job_start_date") or lead.get("job_start_date")
        if start:
            d = date.fromisoformat(str(start)[:10])
            due = datetime.combine(subtract_business_days(d, 2), time(0, 0), tzinfo=BUSINESS_TZ)
            date_only = True
    elif status == "clean":
        last = user_input.get("clean_last_day") or lead.get("clean_last_day")
        if last:
            d = add_business_days(date.fromisoformat(str(last)[:10]), 1)
            due = datetime.combine(d, time(8, 0), tzinfo=BUSINESS_TZ)
    elif status == "inspect":
        due = datetime.combine(today, time(0, 0), tzinfo=BUSINESS_TZ)
        date_only = True
    elif status == "invoice_paid":
        terms = user_input.get("payment_terms_days") or lead.get("payment_terms_days") or DEFAULT_PAYMENT_TERMS_DAYS
        try:
            days = int(terms)
        except (TypeError, ValueError):
            days = DEFAULT_PAYMENT_TERMS_DAYS
        due = datetime.combine(today + timedelta(days=days), time(0, 0), tzinfo=BUSINESS_TZ)
        date_only = True
    elif status == "follow_up":
        due = datetime.combine(today + timedelta(days=2), time(0, 0), tzinfo=BUSINESS_TZ)
        date_only = True

    if user_input.get("next_action_date") and not user_input.get("scheduled_until"):
        d = date.fromisoformat(str(user_input["next_action_date"])[:10])
        tm = user_input.get("next_action_time")
        due = _due_from_fields(d, time.fromisoformat(tm) if tm else None)
        manual = True

    set_next_action_fields(lead, action=action, due=due, set_manually=manual, date_only=date_only)