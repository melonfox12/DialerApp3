"""Pipeline card actions (walk done, quote flows, reschedule, unarchive)."""

from __future__ import annotations

from features._prospects import activity_emit, activity_events as store_api
from shared.infra import utc_now
from shared.next_action import apply_next_action_defaults
from shared.pipeline_lifecycle import (
    DEFAULT_PIPELINE_STATUS,
    PIPELINE_STATUS_KEYS,
    QUOTE_LOST_REASONS,
    pipeline_status_display,
)


def _touch_pipeline(lead: dict, status: str):
    now = utc_now().isoformat()
    lead.setdefault("pipeline_history", []).append({"step": status, "entered_at": now})
    lead["pipeline_status"] = status
    lead["pipeline_status_updated_at"] = now
    lead["pipeline_step"] = status
    lead["pipeline_step_entered_at"] = now


def walk_done(lead: dict, events_store):
    if str(lead.get("pipeline_status")) != "site_walk_booked":
        raise ValueError("Walk done is only for Site Walk Booked.")
    now = utc_now().isoformat()
    lead["site_walk_completed_at"] = now
    _touch_pipeline(lead, "estimating")
    apply_next_action_defaults(lead, "estimating", {"site_walk_completed_at": now})
    if events_store:
        events_store.append(store_api.new_walk_completed_event(lead["id"], now))
    return lead


def reschedule_walk(lead: dict, site_walk_at: str, events_store):
    if not site_walk_at:
        raise ValueError("Reschedule requires a date and time.")
    if not lead.get("site_walk_at"):
        lead["site_walk_at"] = site_walk_at
    else:
        lead["site_walk_at"] = site_walk_at
    apply_next_action_defaults(lead, "site_walk_booked", {"site_walk_at": site_walk_at})
    if events_store:
        events_store.append(
            store_api.new_walk_rescheduled_event(
                lead["id"],
                utc_now().isoformat(),
                disposition="site_walk_booked",
                scheduled_until=site_walk_at,
            ),
        )
    return lead


def quote_followed_up(lead: dict):
    if str(lead.get("pipeline_status")) != "quote_sent":
        raise ValueError("Followed up is only for Quote Sent.")
    apply_next_action_defaults(lead, "quote_sent", {"followed_up": True})
    return lead


def quote_accepted(lead: dict):
    if str(lead.get("pipeline_status")) != "quote_sent":
        raise ValueError("Quote accepted is only for Quote Sent.")
    _touch_pipeline(lead, "contract_deposit")
    apply_next_action_defaults(lead, "contract_deposit", {})
    return lead


def quote_lost(lead: dict, reason: str):
    if str(lead.get("pipeline_status")) != "quote_sent":
        raise ValueError("Quote lost is only for Quote Sent.")
    text = str(reason or "").strip()
    if text not in QUOTE_LOST_REASONS:
        raise ValueError("Choose a lost reason.")
    lead["lost_reason"] = text
    lead["archived_at"] = utc_now().isoformat()
    return lead


def unarchive_lead(lead: dict):
    if not lead.get("archived_at"):
        raise ValueError("Lead is not archived.")
    lead["archived_at"] = None
    lead["lost_reason"] = None
    status = str(lead.get("pipeline_status") or DEFAULT_PIPELINE_STATUS).strip()
    if status not in PIPELINE_STATUS_KEYS:
        status = DEFAULT_PIPELINE_STATUS
        _touch_pipeline(lead, status)
    apply_next_action_defaults(lead, status, {"set_manually": False})
    return lead


def apply_manual_pipeline_status(lead: dict, new_status: str, user_input: dict | None = None):
    status = str(new_status or "").strip()
    if status not in PIPELINE_STATUS_KEYS:
        raise ValueError("Unknown pipeline status.")
    _touch_pipeline(lead, status)
    apply_next_action_defaults(lead, status, user_input or {})
    return lead