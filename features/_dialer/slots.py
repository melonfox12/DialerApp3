"""Fill the open prospect lines, and the calling-window timer that refills them."""

import threading

from features._dialer import calls, rules, voice_session
from features._dialer.caller_id_queue import parallel_dial_line_cap
from shared.dial_policy import prospect_dial_target
from shared.prospect_schema import display_name

AGENT_LINE_CAP = 3


def _prune_finished_lines(state):
    """Drop ended lines still listed in in_flight so open slots can refill."""
    with state.lock:
        rules.clear_stale_active(state)
        for token, call in list(state.in_flight.items()):
            if call.get("end_processed") or call.get("skip_closed"):
                state.in_flight.pop(token, None)
                if state.active is call:
                    state.active = None
            elif call.get("cancelled") and not call.get("picked_up"):
                state.in_flight.pop(token, None)
                if state.active is call:
                    state.active = None


def fill_slots(state):
    try:
        _place_prospect_call(state)
    except Exception as exc:
        state.record_activity(f"Could not start the next call: {exc}", "error")


def request_top_up(state):
    """Fill any open dial slots while other lines may still be ringing."""
    threading.Thread(target=fill_slots, args=(state,), daemon=True).start()


def _place_prospect_call(state):
    _prune_finished_lines(state)
    launches = []
    none_ready = False
    with state.lock:
        rules.clear_stale_active(state)
        if not voice_session.slots_may_dial(state) or state.active or state.pending_outcome:
            return
        prospect_lines = [
            call for call in state.in_flight.values() if call.get("kind") == "prospect"
        ]
        open_slots = max(0, parallel_dial_line_cap(state) - len(prospect_lines))
        if open_slots <= 0:
            return
        leads = state.crm.snapshot()
        if getattr(state, "ai_agent_mode", False):
            dialable = calls._pool_leads(state, leads)
            if len(dialable) < 1 and not prospect_lines:
                state.ai_dial_starved = True
                return
            state.ai_dial_starved = False
        active_leads = {call["lead_id"] for call in state.in_flight.values() if call.get("lead_id")}
        selected = []
        taken = set()
        if open_slots and not getattr(state, "ai_agent_mode", False):
            manual = calls._claim_manual_lead(state, leads, active_leads)
            if manual:
                selected.append(manual)
                active_leads.add(manual["id"])
                taken |= calls._contact_keys(manual)
                open_slots -= 1
        if open_slots:
            pool = [
                lead for lead in calls._pool_leads(state, leads)
                if lead["id"] not in active_leads and not (calls._contact_keys(lead) & taken)
            ]
            if getattr(state, "ai_agent_mode", False):
                line_cap = min(parallel_dial_line_cap(state), AGENT_LINE_CAP)
                occupied = {
                    int(item["slot_index"])
                    for item in prospect_lines
                    if item.get("slot_index") is not None
                }
                free_indices = [index for index in range(line_cap) if index not in occupied]
                batch = pool[: min(open_slots, len(free_indices))]
                if not batch and not prospect_lines:
                    state.ai_dial_starved = len(pool) < 1
                elif len(pool) >= 1:
                    state.ai_dial_starved = False
                for index, lead in zip(free_indices, batch):
                    selected.append((index, lead))
            else:
                selected.extend(pool[:open_slots])
        if open_slots and not selected:
            none_ready = True
        for item in selected:
            if getattr(state, "ai_agent_mode", False) and isinstance(item, tuple):
                slot_index, lead = item
            else:
                slot_index = None
                lead = item
            destination, dial_line = prospect_dial_target(lead)
            if not destination:
                state.record_activity(f"No dialable number for {display_name(lead)}", "call")
                continue
            if getattr(state, "ai_agent_mode", False) and isinstance(item, tuple):
                call = calls._new_call(
                    state, "prospect", lead,
                    slot_index=slot_index,
                    dial_destination=destination,
                    dial_line=dial_line,
                )
            else:
                call = calls._new_call(
                    state, "prospect", lead,
                    dial_destination=destination,
                    dial_line=dial_line,
                )
            call["caller_id"] = calls._next_caller(state)
            launches.append((call, destination))
    if none_ready:
        state.record_activity("No prospect was ready to dial", "call")
    for call, destination in launches:
        name = display_name(call.get("lead") or {})
        if call.get("dial_line") == "alt":
            state.record_activity(f"Dialing {name} (alt phone)", "call")
        else:
            state.record_activity(f"Dialing {name}", "call")
        calls._launch_call(state, call, destination)
    rules._flush_metrics(state)
    _schedule_calling_window_check(state)


def _schedule_calling_window_check(state):
    with state.lock:
        if state.calling_window_timer:
            state.calling_window_timer.cancel()
            state.calling_window_timer = None
        if not state.running or state.paused:
            return
        state.calling_window_timer = threading.Timer(60, _check_calling_window, args=(state,))
        state.calling_window_timer.daemon = True
        state.calling_window_timer.start()


def _check_calling_window(state):
    _prune_finished_lines(state)
    with state.lock:
        state.calling_window_timer = None
        rules.clear_stale_active(state)
        prospect_lines = [
            call for call in state.in_flight.values() if call.get("kind") == "prospect"
        ]
        should_fill = (
            voice_session.slots_may_dial(state)
            and not state.active and not state.pending_outcome
            and len(prospect_lines) < parallel_dial_line_cap(state)
        )
    if should_fill:
        fill_slots(state)
    else:
        _schedule_calling_window_check(state)
