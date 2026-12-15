"""Section 10 acceptance map for pipeline, next action, and dialer lead rules."""

import tempfile
import unittest
from pathlib import Path

from features._prospects.activity_events import LocalActivityEventsStore
from features.pipeline_actions import walk_done
from features.pipeline_lead_rules import apply_disposition_pipeline_effects
from features.prospects import ProspectStore
from shared.next_action import apply_next_action_defaults
from shared.pipeline_lifecycle import PIPELINE_STATUS_KEYS, PIPELINE_STATUSES
from shared.vocabulary import NO_ANSWER_COOLDOWN_HOURS


class AcceptancePipelineTests(unittest.TestCase):
    def test_nine_pipeline_columns_no_conversation(self):
        keys = [item["key"] for item in PIPELINE_STATUSES]
        self.assertEqual(len(keys), 9)
        self.assertNotIn("conversation", keys)

    def test_moved_up_moves_right_person_with_due(self):
        lead = {"id": "1", "pipeline_status": "new"}
        apply_disposition_pipeline_effects(lead, "moved_up")
        self.assertEqual(lead["pipeline_status"], "right_person")
        self.assertTrue(lead.get("next_action_date"))

    def test_no_answer_uses_four_hour_cooldown_constant(self):
        self.assertEqual(NO_ANSWER_COOLDOWN_HOURS, 4)

    def test_callback_manual_due_blocks_no_answer_push(self):
        lead = {
            "id": "1",
            "pipeline_status": "new",
            "next_action_date": "2026-12-20",
            "next_action_time": "14:00",
            "next_action_set_manually": True,
        }
        before = lead["next_action_date"]
        apply_disposition_pipeline_effects(lead, "no_answer")
        self.assertEqual(lead["next_action_date"], before)

    def test_site_walk_booked_sets_fields(self):
        lead = {"id": "1", "pipeline_status": "new"}
        walk = "2026-12-11T10:00:00-05:00"
        apply_disposition_pipeline_effects(
            lead, "site_walk_booked", site_walk_at=walk, scheduled_until=walk,
        )
        self.assertEqual(lead["pipeline_status"], "walk_booked")
        self.assertEqual(lead["site_walk_at"], walk)

    def test_walk_done_stays_walk_booked_with_due(self):
        with tempfile.TemporaryDirectory() as directory:
            events = LocalActivityEventsStore(Path(directory) / "crm")
            lead = {"id": "1", "pipeline_status": "walk_booked", "site_walk_at": "2026-12-11T10:00:00-05:00"}
            walk_done(lead, events)
            self.assertEqual(lead["pipeline_status"], "walk_booked")
            self.assertTrue(lead.get("site_walk_completed_at"))
            self.assertTrue(lead.get("next_action_date"))

    def test_drag_to_quoted_after_walk_booked(self):
        with tempfile.TemporaryDirectory() as directory:
            crm = ProspectStore(Path(directory) / "crm", activity_events=LocalActivityEventsStore(Path(directory) / "crm"))
            crm.leads = [{
                "id": "1",
                "phone": "+12025550101",
                "pipeline_status": "walk_booked",
                "site_walk_at": "2026-12-11T10:00:00-05:00",
                "status": "booked",
            }]
            crm.save()
            crm.set_pipeline_step("1", "quoted")
            row = next(item for item in crm.snapshot_for_activity() if item["id"] == "1")
            self.assertEqual(row["pipeline_status"], "quoted")

    def test_disqualified_sets_lost_pipeline_and_call_status(self):
        with tempfile.TemporaryDirectory() as directory:
            crm = ProspectStore(Path(directory) / "crm")
            crm.leads = [{"id": "1", "phone": "+12025550101", "pipeline_status": "new", "status": "new"}]
            crm.save()
            crm.set_status("1", "disqualified", disposition="disqualified")
            row = crm.leads[0]
            self.assertEqual(row["status"], "disqualified")
            self.assertEqual(row["pipeline_status"], "lost_not_a_fit")

    def test_site_walk_at_not_cleared_on_reschedule(self):
        lead = {"id": "1", "pipeline_status": "walk_booked", "site_walk_at": "2026-12-11T10:00:00-05:00"}
        apply_disposition_pipeline_effects(
            lead, "site_walk_booked", site_walk_at="2026-12-12T10:00:00-05:00",
        )
        self.assertTrue(lead.get("site_walk_at"))
        self.assertNotEqual(lead["site_walk_at"], None)

    def test_manual_pipeline_backward_allowed(self):
        with tempfile.TemporaryDirectory() as directory:
            crm = ProspectStore(Path(directory) / "crm")
            crm.leads = [{"id": "1", "phone": "+12025550101", "pipeline_status": "quoted", "status": "new"}]
            crm.save()
            crm.set_pipeline_status("1", "new")
            self.assertEqual(crm.leads[0]["pipeline_status"], "new")

    def test_all_pipeline_status_keys_valid(self):
        for key in PIPELINE_STATUS_KEYS:
            apply_next_action_defaults({"id": "1", "pipeline_status": key}, key, {})


if __name__ == "__main__":
    unittest.main()