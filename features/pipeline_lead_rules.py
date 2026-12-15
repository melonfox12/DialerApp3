"""Pipeline_status and next-action effects from dialer dispositions and card actions."""

from __future__ import annotations

from shared.call_workflow import DISQUALIFIED_DISPOSITION, MOVED_UP_DISPOSITION
from shared.dial_policy import is_connected_call_log_entry
from shared.infra import utc_now
from shared.next_action import apply_next_action_defaults
from shared.pipeline_lifecycle import (
    CALLBACK_DISPOSITION,
    DEFAULT_PIPELINE_STATUS,
    QUOTE_SENT_DISPOSITION,
    SITE_WALK_BOOKED_DISPOSITION,
    can_auto_advance_pipeline_status,
    normalize_disposition_key,
    pipeline_status_display,
)
from shared.vocabulary import NO_ANSWER_COOLDOWN_HOURS, NOT_CONNECTED_CALL_ANSWERS

_NO_PICKUP_DISPOSITIONS = frozenset({"no_answer", "busy", "voicemail", "failed", "call_later"})
_DISQUALIFY_DISPOSITIONS = frozenset({
    DISQUALIFIED_DISPOSITION,
    "not_interested",
    "do_not_call",
})
_MOVED_UP_DISPOSITIONS = frozenset({
    MOVED_UP_DISPOSITION,
    "send_info",
    "qualified",
})


def _commit_pipeline(lead: dict, new_status: str) -> tuple[str | None, str | None]:
    now = utc_now().isoformat()
    current = str(lead.get("pipeline_status") or DEFAULT_PIPELINE_STATUS).strip()
    if current != new_status:
        lead.setdefault("pipeline_history", []).append({"step": new_status, "entered_at": now})
    lead["pipeline_status"] = new_status
    lead["pipeline_status_updated_at"] = now
    lead["pipeline_step"] = new_status
    lead["pipeline_step_entered_at"] = now
    return new_status, f"Moved to {pipeline_status_display(new_status)}"


def call_was_live_connection(call: dict | None, call_log_entry: dict | None) -> bool:
    if call_log_entry:
        if not is_connected_call_log_entry(call_log_entry):
            return False
        answered = str(call_log_entry.get("answered_by") or "")
        return answered not in NOT_CONNECTED_CALL_ANSWERS
    if not call:
        return False
    if not call.get("picked_up"):
        return False
    if str(call.get("answered_by") or "") == "voicemail":
        return False
    return True


def apply_disposition_pipeline_effects(
    lead: dict,
    disposition: str | None,
    *,
    call=None,
    call_log_entry=None,
    scheduled_until: str | None = None,
    explicit_callback: bool = False,
    site_walk_at: str | None = None,
    lost_reason: str | None = None,
):
    """
    Mutate lead for pipeline fields after a disposition. Returns (toast_or_none).
    Automatic rules respect can_auto_advance_pipeline_status.
    """
    disp = normalize_disposition_key(disposition)
    current = str(lead.get("pipeline_status") or DEFAULT_PIPELINE_STATUS).strip()
    toast = None

    if disp == "wrong_number":
        lead["lost_reason"] = lost_reason or "Wrong number"
        lead["archived_at"] = utc_now().isoformat()
        return None

    if disp in _DISQUALIFY_DISPOSITIONS:
        lead["lost_reason"] = lost_reason or "Disqualified"
        target = "lost_not_a_fit"
        if can_auto_advance_pipeline_status(current, target) or current == target:
            _, toast = _commit_pipeline(lead, target)
        apply_next_action_defaults(lead, lead["pipeline_status"], {})
        return toast

    if disp in _MOVED_UP_DISPOSITIONS:
        target = "right_person"
        if can_auto_advance_pipeline_status(current, target):
            _, toast = _commit_pipeline(lead, target)
        apply_next_action_defaults(lead, lead["pipeline_status"], {"connected_other": True, "set_manually": False})
        return toast

    if disp == SITE_WALK_BOOKED_DISPOSITION:
        walk_iso = site_walk_at or scheduled_until
        if not walk_iso:
            if not lead.get("booked_at"):
                lead["booked_at"] = utc_now().isoformat()
            target = "right_person"
            if can_auto_advance_pipeline_status(current, target):
                _, toast = _commit_pipeline(lead, target)
            apply_next_action_defaults(lead, lead["pipeline_status"], {"connected_other": True})
            return toast
        if not lead.get("site_walk_at"):
            lead["site_walk_at"] = walk_iso
        else:
            lead["site_walk_at"] = walk_iso
        target = "walk_booked"
        if can_auto_advance_pipeline_status(current, target):
            _, toast = _commit_pipeline(lead, target)
        apply_next_action_defaults(lead, lead["pipeline_status"], {"site_walk_at": walk_iso})
        return toast

    if disp == QUOTE_SENT_DISPOSITION:
        lead["quote_sent_at"] = utc_now().isoformat()
        target = "quoted"
        if can_auto_advance_pipeline_status(current, target):
            _, toast = _commit_pipeline(lead, target)
        apply_next_action_defaults(lead, lead["pipeline_status"], {"quote_sent_at": lead["quote_sent_at"]})
        return toast

    if disp == CALLBACK_DISPOSITION:
        if not scheduled_until:
            raise ValueError("Callback requires a date.")
        if current != "new" and not can_auto_advance_pipeline_status(current, "new"):
            pass
        else:
            if current != "new":
                _commit_pipeline(lead, "new")
        apply_next_action_defaults(
            lead,
            "new",
            {"scheduled_until": scheduled_until, "set_manually": True},
        )
        return None

    if disp in _NO_PICKUP_DISPOSITIONS or disp == "no_answer":
        from shared.next_action import future_callback_blocks_no_answer

        if current == "new" and not future_callback_blocks_no_answer(lead):
            apply_next_action_defaults(
                lead,
                "new",
                {
                    "no_answer_at": utc_now().isoformat(),
                    "cooldown_hours": NO_ANSWER_COOLDOWN_HOURS,
                    "set_manually": False,
                },
            )
        return None

    return None