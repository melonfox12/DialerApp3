"""Automatic pipeline_status moves after call dispositions (forward-only)."""

from __future__ import annotations

from features.pipeline_lead_rules import apply_disposition_pipeline_effects
from shared.pipeline_lifecycle import pipeline_status_display


def pipeline_status_display_label(key: str) -> str:
    return pipeline_status_display(key)


def apply_pipeline_rules_for_call(lead, call, disposition, *, call_log_entry=None, scheduled_until=None, **kwargs):
    """Return (new_status_or_none, toast_label_or_none). Mutates lead when advancing."""
    before = lead.get("pipeline_status")
    toast = apply_disposition_pipeline_effects(
        lead,
        disposition,
        call=call,
        call_log_entry=call_log_entry,
        scheduled_until=scheduled_until,
        **kwargs,
    )
    after = lead.get("pipeline_status")
    if after != before and toast:
        return after, toast
    if after != before:
        return after, f"Moved to {pipeline_status_display_label(after)}"
    return None, toast