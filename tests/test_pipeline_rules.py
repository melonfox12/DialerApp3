import unittest

from features.pipeline_lead_rules import apply_disposition_pipeline_effects
from shared.pipeline_lifecycle import CALLBACK_DISPOSITION, SITE_WALK_BOOKED_DISPOSITION


def lead(status="lead"):
    return {"id": "1", "pipeline_status": status, "status": "new"}


class PipelineRulesTest(unittest.TestCase):
    def test_connected_follow_up_stays_lead_with_due(self):
        row = lead()
        call = {"picked_up": True, "answered_by": "human"}
        log = {"connected": True, "answered_by": "human", "duration_seconds": 125}
        apply_disposition_pipeline_effects(row, "send_info", call=call, call_log_entry=log)
        self.assertEqual(row["pipeline_status"], "lead")
        self.assertTrue(row.get("next_action_date"))

    def test_site_walk_booked_moves(self):
        row = lead()
        apply_disposition_pipeline_effects(
            row,
            SITE_WALK_BOOKED_DISPOSITION,
            site_walk_at="2026-12-11T15:00:00-05:00",
            scheduled_until="2026-12-11T15:00:00-05:00",
        )
        self.assertEqual(row["pipeline_status"], "site_walk_booked")
        self.assertEqual(row["site_walk_at"], "2026-12-11T15:00:00-05:00")

    def test_site_walk_booked_does_not_move_backward(self):
        row = lead("clean")
        apply_disposition_pipeline_effects(
            row,
            SITE_WALK_BOOKED_DISPOSITION,
            site_walk_at="2026-12-11T15:00:00-05:00",
        )
        self.assertEqual(row["pipeline_status"], "clean")

    def test_callback_sets_manual_due(self):
        row = lead()
        apply_disposition_pipeline_effects(
            row,
            CALLBACK_DISPOSITION,
            scheduled_until="2026-12-20T14:00:00-05:00",
        )
        self.assertEqual(row["pipeline_status"], "lead")
        self.assertTrue(row.get("next_action_set_manually"))

    def test_disqualified_archives(self):
        row = lead()
        apply_disposition_pipeline_effects(row, "disqualified")
        self.assertTrue(row.get("archived_at"))


if __name__ == "__main__":
    unittest.main()