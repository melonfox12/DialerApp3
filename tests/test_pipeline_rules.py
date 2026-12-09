import unittest

from features.pipeline_rules import apply_pipeline_rules_for_call
from shared.pipeline_lifecycle import SITE_WALK_BOOKED_DISPOSITION


def lead(status="lead"):
    return {"id": "1", "pipeline_status": status, "status": "new"}


def connected_call(seconds):
    return {
        "picked_up": True,
        "answered_by": "human",
        "connected_at": "2026-12-09T15:00:00+00:00",
        "ended_at": "2026-12-09T15:00:25+00:00",
    }, {
        "connected": True,
        "answered_by": "human",
        "duration_seconds": seconds,
    }


class PipelineRulesTest(unittest.TestCase):
    def test_connected_25s_callback_moves_to_conversation(self):
        row = lead()
        call, log = connected_call(25)
        apply_pipeline_rules_for_call(row, call, "follow_up", call_log_entry=log)
        self.assertEqual(row["pipeline_status"], "conversation")

    def test_connected_15s_does_not_move(self):
        row = lead()
        call, log = connected_call(15)
        apply_pipeline_rules_for_call(row, call, "follow_up", call_log_entry=log)
        self.assertEqual(row["pipeline_status"], "lead")

    def test_voicemail_does_not_move(self):
        row = lead()
        call = {"picked_up": False, "answered_by": "voicemail"}
        log = {"connected": False, "answered_by": "voicemail", "duration_seconds": 120}
        apply_pipeline_rules_for_call(row, call, "follow_up", call_log_entry=log)
        self.assertEqual(row["pipeline_status"], "lead")

    def test_late_stage_not_moved_by_conversation_rule(self):
        row = lead("estimate_quote")
        call, log = connected_call(25)
        apply_pipeline_rules_for_call(row, call, "follow_up", call_log_entry=log)
        self.assertEqual(row["pipeline_status"], "estimate_quote")

    def test_site_walk_booked_moves_from_lead(self):
        row = lead()
        apply_pipeline_rules_for_call(row, None, SITE_WALK_BOOKED_DISPOSITION)
        self.assertEqual(row["pipeline_status"], "site_walk")

    def test_site_walk_booked_does_not_move_backward(self):
        row = lead("clean")
        apply_pipeline_rules_for_call(row, None, SITE_WALK_BOOKED_DISPOSITION)
        self.assertEqual(row["pipeline_status"], "clean")


if __name__ == "__main__":
    unittest.main()