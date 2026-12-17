"""E2E audit log helpers (Playwright-only env)."""

import json
import os
import tempfile
import unittest
from pathlib import Path

from shared import e2e_audit


class E2eAuditTests(unittest.TestCase):
    def tearDown(self):
        os.environ.pop("DIALER_E2E_AUDIT_LOG", None)

    def test_pipeline_step_falls_back_to_pipeline_status(self):
        with tempfile.TemporaryDirectory() as directory:
            log_path = Path(directory) / "audit.jsonl"
            os.environ["DIALER_E2E_AUDIT_LOG"] = str(log_path)
            self.assertTrue(e2e_audit.audit_enabled())

            e2e_audit.record_prospect_routing(
                {
                    "id": "lead-1",
                    "status": "new",
                    "pipeline_step": None,
                    "pipeline_status": "new",
                    "contact_name": "Test Co",
                },
                disposition="",
                source="set_status",
            )

            lines = e2e_audit.read_audit_lines()
            self.assertEqual(len(lines), 1)
            self.assertEqual(lines[0]["pipeline_step"], "new")
            self.assertEqual(lines[0]["event"], "prospect_routed")

    def test_prefers_explicit_pipeline_step_over_status(self):
        with tempfile.TemporaryDirectory() as directory:
            log_path = Path(directory) / "audit.jsonl"
            os.environ["DIALER_E2E_AUDIT_LOG"] = str(log_path)

            e2e_audit.record_prospect_routing(
                {
                    "id": "lead-2",
                    "status": "moved_up",
                    "pipeline_step": "walk_booked",
                    "pipeline_status": "right_person",
                },
            )

            row = json.loads(log_path.read_text(encoding="utf-8").strip())
            self.assertEqual(row["pipeline_step"], "walk_booked")


if __name__ == "__main__":
    unittest.main()