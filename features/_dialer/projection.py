"""Public and live snapshots."""

from features._dialer import calls, voice_session
from features._dialer.rules import clear_stale_active, dialer_stage, new_session, recent_streak
from features import ai_agents, ai_voice_runtime
from shared.dial_policy import (
    global_dialer_pool,
    leads_for_timezone_counts,
    prospect_dial_target,
    resolve_pool_status,
    unique_business_types,
)
from features._dialer.caller_id_queue import (
    caller_id_capacity,
    parallel_dial_line_cap,
    public_queue_view,
    sync_dialer_caller_pool,
)
from shared.vocabulary import DEFAULT_PARALLEL_DIAL_LINES, MAX_PARALLEL_DIAL_LINES
from shared.infra import utc_now
from shared.prospect_schema import display_name

def crm_catalog(state, leads=None):
    """Lead rows plus derived pool, timezone counts, and summary counts."""
    leads = leads if leads is not None else state.crm.snapshot()
    pool_status = resolve_pool_status(getattr(state, "dial_pool_status", None))
    business_type = getattr(state, "selected_business_type", None) or None
    groups = state.crm.timezone_groups(
        leads_for_timezone_counts(leads, pool_status, utc_now(), selected_business_type=business_type),
    )
    pool = calls._pool_leads(state, leads)
    busy = calls._busy_lead_ids(state)
    dialer_pool = global_dialer_pool(
        leads,
        busy_ids=busy,
        selected_timezone=state.selected_timezone,
        selected_business_type=getattr(state, "selected_business_type", None) or None,
    )
    pipeline_revision = getattr(state.crm, "pipeline_revision", 0)
    return {
        "leads_version": getattr(state.crm, "revision", 0),
        "pipeline_steps": state.crm.pipeline_steps_for_catalog(),
        "pipeline_revision": pipeline_revision,
        "leads": leads,
        "pool": pool,
        "global_dialer_pool": dialer_pool,
        "timezone_groups": [{"name": name, "count": count} for name, count in groups],
        "business_type_options": unique_business_types(leads),
        "counts": {
            "total": len(leads),
            "new": sum(lead["status"] == "new" for lead in leads),
            "calling": 0,
            "booked": sum(lead["status"] == "booked" for lead in leads),
        },
        "import_columns": state.crm.import_columns(),
    }


def _attach_catalog_sidecars(state, catalog):
    archive = getattr(state, "dial_archive", None)
    if archive is not None:
        catalog["archived_dials"] = archive.snapshot()
        catalog["dials_version"] = archive.revision
    else:
        catalog["archived_dials"] = []
        catalog["dials_version"] = 0
    records = getattr(state, "dial_records", None)
    if records is not None:
        catalog["dial_records"] = records.list_summaries()
        catalog["dial_records_version"] = records.revision
    else:
        catalog["dial_records"] = []
        catalog["dial_records_version"] = 0
    with state.lock:
        in_flight = len([call for call in state.in_flight.values() if call["kind"] == "prospect"])
    catalog["counts"]["calling"] = in_flight
    return catalog


def leads_catalog(state):
    """Full CRM table payload for GET /api/leads."""
    catalog = crm_catalog(state)
    return _attach_catalog_sidecars(state, catalog)


def leads_catalog_page(state, *, offset=0, limit=50, status_filter="all", state_filter="", archive_mode="active"):
    """Dialer pool metadata plus one page of prospect rows for the Prospects table."""
    all_leads = state.crm.snapshot()
    catalog = crm_catalog(state, leads=all_leads)
    page = state.crm.list_page(
        offset, limit, status=status_filter, state_code=state_filter, archive_mode=archive_mode,
    )
    catalog["leads"] = page["leads"]
    catalog["leads_pagination"] = {
        "offset": page["offset"],
        "limit": page["limit"],
        "has_more": page["has_more"],
    }
    catalog["state_options"] = sorted({
        str(lead.get("state") or "").strip()
        for lead in all_leads
        if str(lead.get("state") or "").strip()
    })
    return _attach_catalog_sidecars(state, catalog)


def public_state(state, include_leads=False):
    leads = state.crm.snapshot()
    with state.lock:
        active_call = clear_stale_active(state)
        active_id = active_call.get("lead_id") if active_call else None
        prospect_calls = [call for call in state.in_flight.values() if call["kind"] == "prospect"]
        transcript_call = active_call or next(
            (call for call in prospect_calls if call.get("picked_up") or call["state"] == "live"),
            None,
        )
        current_call = transcript_call or (prospect_calls[0] if prospect_calls else None)
        pending_id = state.pending_outcome
        records = [
            {
                "lead_id": call["lead_id"],
                "name": display_name(call.get("lead") or {}),
                "state": call["state"],
                "caller_id": call.get("caller_id") or "",
                "answered_by": call.get("answered_by") or "",
                "slot_index": call.get("slot_index"),
                "dialed_phone": call.get("dialed_phone") or "",
                "dial_line": call.get("dial_line") or "main",
            }
            for call in prospect_calls
        ]
        view = {
            "running": state.running,
            "paused": state.paused,
            "agent_ready": state.agent_ready,
            "voice_profile": voice_session.voice_profile(state),
            "requires_browser_voice": voice_session.requires_browser_voice(state),
            "active_lead_id": active_id,
            "pending_outcome_id": pending_id,
            "in_flight": records,
            "current_caller_id": (current_call or {}).get("caller_id") or "",
            "pickup_answered_by": (active_call or {}).get("answered_by") or "",
            "last_error": state.last_error,
            "last_event": state.last_event,
            "activity_log": list(state.activity_log),
            "live_transcript": {
                "lead_id": transcript_call.get("lead_id") if transcript_call else None,
                "partials": list(transcript_call.get("transcript_partials", {}).values()) if transcript_call else [],
                "lines": list(transcript_call.get("transcript_lines", [])) if transcript_call else [],
                "transcribing": bool(transcript_call and transcript_call.get("transcribing")),
                "answered_by": (transcript_call or {}).get("answered_by") or "",
            },
            "session": dict(state.session) if state.session else None,
            "advance_at": state.advance_at,
            "active_call_started_at": active_call.get("connected_at") if active_call else None,
            "manual_lead_id": state.manual_lead_id,
            "tag_call": {
                "lead_id": state.taggable_call.get("lead_id"),
                "outcome": state.taggable_call.get("outcome"),
                "connected_at": state.taggable_call.get("connected_at"),
            } if state.taggable_call else None,
        }
    callers = sync_dialer_caller_pool(state)
    view["caller_ids"] = callers
    by_id = {lead["id"]: lead for lead in leads if lead.get("id")}
    view["active_lead"] = by_id.get(active_id)
    view["pending_outcome"] = by_id.get(pending_id)
    catalog = crm_catalog(state, leads)
    view["leads_version"] = catalog["leads_version"]
    view["pipeline_steps"] = catalog["pipeline_steps"]
    view["pipeline_revision"] = catalog["pipeline_revision"]
    view["timezone_groups"] = catalog["timezone_groups"]
    view["counts"] = dict(catalog["counts"])
    view["counts"]["calling"] = len(view["in_flight"])
    view["selected_timezone"] = state.selected_timezone
    view["selected_business_type"] = getattr(state, "selected_business_type", None) or ""
    view["dial_pool_status"] = resolve_pool_status(getattr(state, "dial_pool_status", None))
    view["caller_id_queue"] = public_queue_view(state)
    view["parallel_dial_lines"] = int(getattr(state, "parallel_dial_lines", DEFAULT_PARALLEL_DIAL_LINES) or 1)
    view["caller_id_capacity"] = caller_id_capacity(state)
    view["parallel_dial_lines_max"] = MAX_PARALLEL_DIAL_LINES
    view["parallel_dial_line_cap"] = parallel_dial_line_cap(state)
    view["pool"] = catalog["pool"]
    view["global_dialer_pool"] = catalog.get("global_dialer_pool") or []
    view["global_dialer_pool_count"] = len(view["global_dialer_pool"])
    view["ai_agents"] = ai_agents.agents_public_view(state)
    view.update(ai_voice_runtime.public_status(state))
    view["ai_dial_starved"] = bool(getattr(state, "ai_dial_starved", False))
    if getattr(state, "ai_agent_mode", False) and getattr(state, "ai_agent_id", None):
        pool_stats = ai_agents.agent_pool_stats(state)
        view["agent_pool_total"] = pool_stats["agent_pool_total"]
        view["agent_pool_dialable"] = pool_stats["agent_pool_dialable"]
        view["queue_count"] = pool_stats["agent_pool_total"]
    if include_leads:
        view["leads"] = leads
    preferences = state.read_settings()
    view["settings"] = {
        "session_goal": int(preferences["SESSION_GOAL"]),
        "conversation_threshold": int(preferences["CONVERSATION_THRESHOLD_SECONDS"]),
        "auto_advance_delay": int(preferences["AUTO_ADVANCE_DELAY_SECONDS"]),
        "sounds_enabled": preferences["SOUNDS_ENABLED"].lower() == "true",
        "sound_volume": int(preferences["SOUND_VOLUME"]),
        "break_nudge_minutes": int(preferences["BREAK_NUDGE_MINUTES"]),
        "calling_start_hour": int(preferences["CALLING_START_HOUR"]),
        "calling_end_hour": int(preferences["CALLING_END_HOUR"]),
        "opening_script": preferences["OPENING_SCRIPT"],
    }
    view["next_lead"] = by_id.get(view.get("manual_lead_id")) or next(iter(view["pool"]), None)
    if active_call:
        view["active_dial_line"] = active_call.get("dial_line") or "main"
        view["active_dialed_phone"] = active_call.get("dialed_phone") or ""
    else:
        view["active_dial_line"] = "main"
        view["active_dialed_phone"] = ""
    next_lead = view.get("next_lead")
    if next_lead:
        next_phone, next_line = prospect_dial_target(next_lead)
        view["next_dial_phone"] = next_phone
        view["next_dial_line"] = next_line
    else:
        view["next_dial_phone"] = ""
        view["next_dial_line"] = "main"
    view["queue_count"] = state.queue_total if state.session else len(view["pool"])
    view["stage"] = dialer_stage(
        view["running"], view["paused"], active_call,
        bool(pending_id), view["in_flight"],
    )
    session = view.pop("session")
    if session:
        session["current_streak"] = recent_streak(session)
    view["session_stats"] = {
        key: value for key, value in (session or new_session()).items()
        if key != "connect_times"
    }
    view["in_flight"] = [
        {**item, "lead": by_id.get(item["lead_id"])} for item in view["in_flight"]
    ]
    return view


def live_state(state):
    view = public_state(state, include_leads=False)
    view.pop("pool", None)
    return view
