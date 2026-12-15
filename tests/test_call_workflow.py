import unittest
from datetime import timedelta

from shared.dial_policy import callback_timer_active, expire_callback_to_new, matches_dial_pool
from shared.infra import utc_now


class CallWorkflowTests(unittest.TestCase):
    def test_callback_timer_blocks_new_pool(self):
        future = (utc_now() + timedelta(hours=2)).isoformat()
        lead = {"status": "dialed", "scheduled_until": future}
        self.assertTrue(callback_timer_active(lead))
        self.assertFalse(matches_dial_pool(lead, "new"))

    def test_expired_callback_returns_to_new(self):
        past = (utc_now() - timedelta(minutes=1)).isoformat()
        lead = {"status": "dialed", "scheduled_until": past}
        self.assertTrue(expire_callback_to_new(lead))
        self.assertEqual(lead["status"], "new")
        self.assertIsNone(lead.get("scheduled_until"))
        self.assertTrue(matches_dial_pool(lead, "new"))


if __name__ == "__main__":
    unittest.main()