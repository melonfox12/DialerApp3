"""Frozen Eastern-time tests for next-action due dates and related dialer rules."""

from __future__ import annotations

import tempfile
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from features._prospects.activity_events import LocalActivityEventsStore, new_walk_booked_event
from features.pipeline_actions import quote_followed_up, reschedule_walk, walk_done
from features.pipeline_lead_rules import apply_disposition_pipeline_effects
from shared.activity_rules import aggregate_day
from shared.dial_policy import is_dialable_callback
from shared.next_action import apply_next_action_defaults
from shared.vocabulary import NO_ANSWER_COOLDOWN_HOURS

ET = ZoneInfo("America/New_York")


def et(y, m, d, hour=0, minute=0):
    return datetime(y, m, d, hour, minute, tzinfo=ET)


def to_utc(local: datetime) -> datetime:
    return local.astimezone(ZoneInfo("UTC"))


@contextmanager
def freeze_eastern(local: datetime):
    utc = to_utc(local)
    targets = (
        "shared.infra.utc_now",
        "shared.next_action.utc_now",
        "features.pipeline_lead_rules.utc_now",
        "features.pipeline_actions.utc_now",
    )
    patches = [patch(target, return_value=utc) for target in targets]
    try:
        for item in patches:
            item.start()
        yield
    finally:
        for item in patches:
            item.stop()


def lead_row(**extra):
    base = {"id": "p1", "pipeline_status": "lead", "status": "new"}
    base.update(extra)
    return base


def apply_no_answer(lead, when):
    with freeze_eastern(when):
        apply_disposition_pipeline_effects(lead, "no_answer")
        due = when + timedelta(hours=NO_ANSWER_COOLDOWN_HOURS)
        lead["status"] = "dialed"
        lead["scheduled_until"] = to_utc(due).isoformat()


def card_due_datetime(lead) -> datetime:
    d = lead.get("next_action_date")
    if not d:
        raise AssertionError("missing next_action_date")
    t = lead.get("next_action_time")
    if t:
        return datetime.fromisoformat(f"{d}T{t}:00").replace(tzinfo=ET)
    return datetime.fromisoformat(d).replace(tzinfo=ET)


class NextActionFrozenClockTests(unittest.TestCase):
    def test_no_answer_tue_10am_due_2pm_not_redial_before(self):
        lead = lead_row()
        when = et(2026, 12, 8, 10, 0)  # Tue
        apply_no_answer(lead, when)
        due = card_due_datetime(lead)
        self.assertEqual(due, et(2026, 12, 8, 14, 0))
        at_130 = to_utc(et(2026, 12, 8, 13, 30))
        at_2 = to_utc(et(2026, 12, 8, 14, 0))
        self.assertFalse(is_dialable_callback(lead, at_130))
        self.assertTrue(is_dialable_callback(lead, at_2))

    def test_no_answer_tue_3pm_due_wed_9am(self):
        lead = lead_row()
        apply_no_answer(lead, et(2026, 12, 8, 15, 0))
        due = card_due_datetime(lead)
        self.assertEqual(due.date(), et(2026, 12, 9).date())
        self.assertEqual(lead.get("next_action_time"), "09:00")

    def test_no_answer_fri_3pm_due_mon_9am(self):
        lead = lead_row()
        apply_no_answer(lead, et(2026, 12, 11, 15, 0))  # Fri
        due = card_due_datetime(lead)
        self.assertEqual(due.date(), et(2026, 12, 14).date())  # Mon
        self.assertEqual(lead.get("next_action_time"), "09:00")

    def test_two_no_answers_each_push_four_hours(self):
        lead = lead_row()
        apply_no_answer(lead, et(2026, 12, 8, 10, 0))
        self.assertEqual(card_due_datetime(lead), et(2026, 12, 8, 14, 0))
        apply_no_answer(lead, et(2026, 12, 8, 14, 5))
        due = card_due_datetime(lead)
        self.assertEqual(due.date(), et(2026, 12, 9).date())
        self.assertEqual(lead.get("next_action_time"), "09:00")

    def test_future_callback_not_moved_by_later_no_answer(self):
        lead = lead_row()
        callback_due = et(2026, 12, 20, 14, 0)
        with freeze_eastern(et(2026, 12, 8, 10, 0)):
            apply_disposition_pipeline_effects(
                lead,
                "callback",
                scheduled_until=to_utc(callback_due).isoformat(),
            )
        saved_date = lead["next_action_date"]
        saved_time = lead["next_action_time"]
        apply_no_answer(lead, et(2026, 12, 8, 15, 0))
        self.assertEqual(lead["next_action_date"], saved_date)
        self.assertEqual(lead["next_action_time"], saved_time)

    def test_connected_other_thu_due_tue(self):
        lead = lead_row()
        thu = et(2026, 12, 10, 11, 0)  # Thu
        log = {"connected": True, "answered_by": "human", "duration_seconds": 90}
        with freeze_eastern(thu):
            apply_disposition_pipeline_effects(lead, "send_info", call_log_entry=log)
        self.assertEqual(lead["pipeline_status"], "lead")
        self.assertEqual(lead["next_action_date"], "2026-12-15")  # Tue (+3 business days)

    def test_walk_done_11am_due_3pm(self):
        lead = {
            "id": "1",
            "pipeline_status": "site_walk_booked",
            "site_walk_at": et(2026, 12, 8, 10, 0).isoformat(),
        }
        with tempfile.TemporaryDirectory() as directory:
            store = LocalActivityEventsStore(Path(directory) / "crm")
            with freeze_eastern(et(2026, 12, 8, 11, 0)):
                walk_done(lead, store)
        self.assertEqual(lead["pipeline_status"], "estimating")
        self.assertEqual(card_due_datetime(lead), et(2026, 12, 8, 15, 0))

    def test_walk_done_3pm_due_wed_9am(self):
        lead = {
            "id": "1",
            "pipeline_status": "site_walk_booked",
            "site_walk_at": et(2026, 12, 8, 10, 0).isoformat(),
        }
        with tempfile.TemporaryDirectory() as directory:
            store = LocalActivityEventsStore(Path(directory) / "crm")
            with freeze_eastern(et(2026, 12, 8, 15, 0)):
                walk_done(lead, store)
        self.assertEqual(card_due_datetime(lead).date(), et(2026, 12, 9).date())
        self.assertEqual(lead.get("next_action_time"), "09:00")

    def test_quote_sent_thu_due_tue(self):
        lead = lead_row(pipeline_status="estimating")
        thu = et(2026, 12, 10, 10, 0)
        with freeze_eastern(thu):
            apply_disposition_pipeline_effects(lead, "quote_sent")
        self.assertEqual(lead["pipeline_status"], "quote_sent")
        self.assertEqual(lead["next_action_date"], "2026-12-15")

    def test_quote_followed_up_resets_three_business_days(self):
        lead = lead_row(
            pipeline_status="quote_sent",
            quote_sent_at=et(2026, 12, 10, 10, 0).isoformat(),
            next_action_date="2026-12-15",
        )
        with freeze_eastern(et(2026, 12, 15, 9, 0)):
            quote_followed_up(lead)
        self.assertEqual(lead["next_action_date"], "2026-12-18")  # Tue follow-up +3 business days

    def test_reschedule_walk_updates_due_without_extra_walk_count(self):
        day = "2026-12-09"
        walk1 = et(2026, 12, 10, 10, 0).isoformat()  # Thu
        walk2 = et(2026, 12, 11, 14, 0).isoformat()  # Fri 2:00 PM
        lead = lead_row(pipeline_status="site_walk_booked", site_walk_at=walk1)
        with tempfile.TemporaryDirectory() as directory:
            store = LocalActivityEventsStore(Path(directory) / "crm")
            with freeze_eastern(et(2026, 12, 9, 9, 0)):
                store.append(
                    new_walk_booked_event(
                        "p1",
                        to_utc(et(2026, 12, 9, 9, 0)).isoformat(),
                        disposition="site_walk_booked",
                    ),
                )
            events = store.snapshot()
            walks_before = aggregate_day([], [], events, day, "America/New_York")["walkthroughs_booked"]
            with freeze_eastern(et(2026, 12, 10, 9, 0)):
                reschedule_walk(lead, walk2, store)
            events = store.snapshot()
            walks_after = aggregate_day([], [], events, day, "America/New_York")["walkthroughs_booked"]
            self.assertEqual(walks_before, 1)
            self.assertEqual(walks_after, 1)
            self.assertEqual(lead["site_walk_at"], walk2)
            self.assertEqual(card_due_datetime(lead), et(2026, 12, 11, 14, 0))
            kinds = [row["kind"] for row in events]
            self.assertIn("walk_rescheduled", kinds)

    def test_schedule_mobilize_clean_invoice_paid_rules(self):
        lead = lead_row()
        apply_next_action_defaults(
            lead,
            "schedule_mobilize",
            {"job_start_date": "2026-12-16"},  # Wed
        )
        self.assertEqual(lead["next_action_date"], "2026-12-14")  # Mon (−2 business days)

        lead = lead_row()
        apply_next_action_defaults(lead, "clean", {"clean_last_day": "2026-12-18"})  # Fri
        self.assertEqual(lead["next_action_date"], "2026-12-21")  # Mon +1 bd @ 8am
        self.assertEqual(lead["next_action_time"], "08:00")

        lead = lead_row()
        with freeze_eastern(et(2026, 12, 8, 10, 0)):
            apply_next_action_defaults(lead, "invoice_paid", {"payment_terms_days": 30})
        self.assertEqual(lead["next_action_date"], "2027-01-07")


if __name__ == "__main__":
    unittest.main()