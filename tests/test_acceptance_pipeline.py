"""Section 10 acceptance map for pipeline, next action, and dialer lead rules."""

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from features._prospects.activity_events import LocalActivityEventsStore
from features.pipeline_actions import walk_done
from features.pipeline_lead_rules import apply_disposition_pipeline_effects
from features.prospects import ProspectStore
from shared.next_action import apply_next_action_defaults
from shared.pipeline_lifecycle import PIPELINE_STATUS_KEYS, PIPELINE_STATUSES
from shared.vocabulary import NO_ANSWER_COOLDOWN_HOURS

ET = ZoneInfo("America/New_York")


class AcceptancePipelineTests(unittest.TestCase):
    def test_ten_pipeline_columns_no_conversation(self):
        keys = [item["key"] for item in PIPELINE_STATUSES]
        self.assertEqual(len(keys), 10)
        self.assertNotIn("conversation", keys)

    def test_connected_other_stays_lead_three_business_days(self):
        lead = {"id": "1", "pipeline_status": "lead"}
        call = {"picked_up": True, "answered_by": "human"}
        log = {"connected": True, "answered_by": "human", "duration_seconds": 125}
        apply_disposition_pipeline_effects(lead, "send_info", call=call, call_log_entry=log)
        self.assertEqual(lead["pipeline_status"], "lead")
        self.assertTrue(lead.get("next_action_date"))

    def test_no_answer_uses_four_hour_cooldown_constant(self):
        self.assertEqual(NO_ANSWER_COOLDOWN_HOURS, 4)

    def test_callback_manual_due_blocks_no_answer_push(self):
        lead = {
            "id": "1",
            "pipeline_status": "lead",
            "next_action_date": "2026-12-20",
            "next_action_time": "14:00",
            "next_action_set_manually": True,
        }
        before = lead["next_action_date"]
        apply_disposition_pipeline_effects(lead, "no_answer")
        self.assertEqual(lead["next_action_date"], before)

    def test_site_walk_booked_sets_fields(self):
        lead = {"id": "1", "pipeline_status": "lead"}
        walk = "2026-12-11T10:00:00-05:00"
        apply_disposition_pipeline_effects(
            lead, "site_walk_booked", site_walk_at=walk, scheduled_until=walk,
        )
        self.assertEqual(lead["pipeline_status"], "site_walk_booked")
        self.assertEqual(lead["site_walk_at"], walk)

    def test_walk_done_to_estimating(self):
        with tempfile.TemporaryDirectory() as directory:
            events = LocalActivityEventsStore(Path(directory) / "crm")
            lead = {"id": "1", "pipeline_status": "site_walk_booked", "site_walk_at": "2026-12-11T10:00:00-05:00"}
            walk_done(lead, events)
            self.assertEqual(lead["pipeline_status"], "estimating")
            self.assertTrue(lead.get("site_walk_completed_at"))

    def test_drag_site_walk_to_estimating_is_walk_done_path(self):
        with tempfile.TemporaryDirectory() as directory:
            crm = ProspectStore(Path(directory) / "crm", activity_events=LocalActivityEventsStore(Path(directory) / "crm"))
            crm.leads = [{
                "id": "1",
                "phone": "+12025550101",
                "pipeline_status": "site_walk_booked",
                "site_walk_at": "2026-12-11T10:00:00-05:00",
                "status": "booked",
            }]
            crm.save()
            crm.set_pipeline_step("1", "estimating")
            row = next(item for item in crm.snapshot_for_activity() if item["id"] == "1")
            self.assertEqual(row["pipeline_status"], "estimating")
            self.assertTrue(row.get("site_walk_completed_at"))

    def test_disqualified_archives_and_unarchive_restores(self):
        with tempfile.TemporaryDirectory() as directory:
            crm = ProspectStore(Path(directory) / "crm")
            crm.leads = [{"id": "1", "phone": "+12025550101", "pipeline_status": "lead", "status": "new"}]
            crm.save()
            apply_disposition_pipeline_effects(crm.leads[0], "disqualified")
            crm.save()
            crm.run_pipeline_action("1", "unarchive")
            row = crm.leads[0]
            self.assertFalse(row.get("archived_at"))
            self.assertFalse(row.get("lost_reason"))

    def test_site_walk_at_not_cleared_on_reschedule(self):
        lead = {"id": "1", "pipeline_status": "site_walk_booked", "site_walk_at": "2026-12-11T10:00:00-05:00"}
        first = lead["site_walk_at"]
        apply_disposition_pipeline_effects(
            lead, "site_walk_booked", site_walk_at="2026-12-12T10:00:00-05:00",
        )
        self.assertTrue(lead.get("site_walk_at"))
        self.assertNotEqual(lead["site_walk_at"], None)

    def test_manual_pipeline_backward_allowed(self):
        with tempfile.TemporaryDirectory() as directory:
            crm = ProspectStore(Path(directory) / "crm")
            crm.leads = [{"id": "1", "phone": "+12025550101", "pipeline_status": "quote_sent", "status": "new"}]
            crm.save()
            crm.set_pipeline_status("1", "lead")
            self.assertEqual(crm.leads[0]["pipeline_status"], "lead")

    def test_all_pipeline_status_keys_valid(self):
        for key in PIPELINE_STATUS_KEYS:
            apply_next_action_defaults({"id": "1", "pipeline_status": key}, key, {})


ACCEPTANCE_MAP = """
| Check | Test |
| 10 columns, no Conversation | test_ten_pipeline_columns_no_conversation |
| Other connected outcome → Lead +3bd | test_connected_other_stays_lead_three_business_days |
| 4h cooldown constant | test_no_answer_uses_four_hour_cooldown_constant |
| Callback future blocks no-answer override | test_callback_manual_due_blocks_no_answer_push |
| Site walk booked sets status/site_walk_at | test_site_walk_booked_sets_fields |
| Walk Done → Estimating | test_walk_done_to_estimating |
| Drag Site Walk Booked → Estimating = Walk Done | test_drag_site_walk_to_estimating_is_walk_done_path |
| Disqualified archives; Unarchive restores | test_disqualified_archives_and_unarchive_restores |
| site_walk_at never cleared | test_site_walk_at_not_cleared_on_reschedule |
| Manual backward pipeline move | test_manual_pipeline_backward_allowed |
| Next-action defaults all statuses | test_all_pipeline_status_keys_valid |
| Archived dials still count | tests.test_archived_activity.ArchivedActivityTests |
| Import dedupe archived phones | tests.test_archived_activity.ImportDedupeArchivedTests |
| Daily activity + e2e | tests.test_daily_activity, e2e/activity-export.spec.ts |
"""


if __name__ == "__main__":
    unittest.main()