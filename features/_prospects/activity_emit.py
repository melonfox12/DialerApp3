"""Emit activity_events from disposition and booking writes (disposition-keyed, not CRM status names)."""

from __future__ import annotations

from shared.activity_rules import WALK_BOOK_DISPOSITIONS, prospect_has_active_walk
from shared.pipeline_lifecycle import SITE_WALK_BOOKED_DISPOSITION, normalize_disposition_key
from features._prospects import activity_events as store_api


def _events_for_prospect(snapshot, prospect_id):
    return [row for row in snapshot if str(row.get("prospect_id") or "") == str(prospect_id)]


def emit_callback_scheduled(events_store, prospect_id, occurred_at, *, scheduled_until, call_log_id=None):
    if not events_store or not scheduled_until:
        return None
    return events_store.append(
        store_api.new_callback_event(
            prospect_id,
            occurred_at,
            scheduled_until=scheduled_until,
            call_log_id=call_log_id,
        ),
    )


def emit_walk_lifecycle(
    events_store,
    snapshot,
    prospect_id,
    occurred_at,
    *,
    disposition,
    previous_booked,
    still_booked,
    scheduled_until=None,
    previous_scheduled_until=None,
):
    """Record walk booked / rescheduled / cancelled from dispositions."""
    if not events_store:
        return
    disp = normalize_disposition_key(disposition)
    prior = _events_for_prospect(snapshot, prospect_id)

    if still_booked and previous_booked:
        if scheduled_until and scheduled_until != (previous_scheduled_until or ""):
            events_store.append(
                store_api.new_walk_rescheduled_event(
                    prospect_id,
                    occurred_at,
                    disposition=disp or SITE_WALK_BOOKED_DISPOSITION,
                    scheduled_until=scheduled_until,
                ),
            )
        return

    if still_booked and disp in WALK_BOOK_DISPOSITIONS and not previous_booked:
        if prospect_has_active_walk(prior, before_iso=occurred_at, at_iso=occurred_at):
            events_store.append(
                store_api.new_walk_rescheduled_event(
                    prospect_id,
                    occurred_at,
                    disposition=disp,
                    scheduled_until=scheduled_until or "",
                ),
            )
        else:
            events_store.append(
                store_api.new_walk_booked_event(
                    prospect_id,
                    occurred_at,
                    disposition=disp,
                    scheduled_until=scheduled_until or "",
                ),
            )
        return

    if previous_booked and not still_booked:
        events_store.append(
            store_api.new_walk_cancelled_event(prospect_id, occurred_at, disposition=disp),
        )


def emit_walk_booking_off_call(events_store, snapshot, prospect_id, occurred_at, *, disposition):
    if not events_store:
        return None
    disp = normalize_disposition_key(disposition or SITE_WALK_BOOKED_DISPOSITION)
    prior = _events_for_prospect(snapshot, prospect_id)
    if prospect_has_active_walk(prior, before_iso=occurred_at, at_iso=occurred_at):
        return events_store.append(
            store_api.new_walk_rescheduled_event(prospect_id, occurred_at, disposition=disp),
        )
    return events_store.append(
        store_api.new_walk_booked_event(prospect_id, occurred_at, disposition=disp),
    )