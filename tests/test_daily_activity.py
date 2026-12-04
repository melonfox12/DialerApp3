import unittest
from datetime import date, datetime, timezone

from features import daily_activity
from features.daily_activity import (
    ACTIVITY_CSV_HEADER,
    aggregate_day,
    aggregate_range,
    build_team_export,
    counts_as_conversation,
    merge_day_totals,
    render_activity_csv,
)


def _lead(lead_id="p1", **extra):
    base = {"id": lead_id, "phone": "+12025550101", "status_history": [], "call_log": []}
    base.update(extra)
    return base


class DailyActivityAggregationTests(unittest.TestCase):
    TZ = "America/New_York"

    def test_29s_not_conversation_30s_is(self):
        short = {"connected": True, "answered_by": "human", "duration_seconds": 29}
        exact = {"connected": True, "answered_by": "human", "duration_seconds": 30}
        self.assertFalse(counts_as_conversation(short))
        self.assertTrue(counts_as_conversation(exact))

    def test_voicemail_and_ai_agent_are_not_conversations(self):
        vm = {"connected": False, "answered_by": "voicemail", "duration_seconds": 120}
        ai = {"connected": True, "answered_by": "human", "duration_seconds": 60, "dial_source": "ai_agent"}
        self.assertFalse(counts_as_conversation(vm))
        self.assertFalse(counts_as_conversation(ai))

    def test_parallel_and_abandoned_lines_count_as_dials_not_conversations(self):
        day = "2026-06-01"
        leads = [_lead(call_log=[
            {"id": "a", "started_at": "2026-06-01T15:00:00+00:00", "connected": False, "answered_by": "no_answer", "duration_seconds": 0},
            {"id": "b", "started_at": "2026-06-01T15:01:00+00:00", "connected": False, "answered_by": "cancelled", "duration_seconds": 0},
        ])]
        totals = aggregate_day(leads, [], day, self.TZ)
        self.assertEqual(totals["dials"], 2)
        self.assertEqual(totals["conversations_30s"], 0)

    def test_local_midnight_splits_days(self):
        leads = [_lead(call_log=[
            {"id": "late", "started_at": "2026-06-02T03:58:00+00:00", "connected": False, "duration_seconds": 0},
            {"id": "early", "started_at": "2026-06-02T04:02:00+00:00", "connected": False, "duration_seconds": 0},
        ])]
        june1 = aggregate_day(leads, [], "2026-06-01", self.TZ)
        june2 = aggregate_day(leads, [], "2026-06-02", self.TZ)
        self.assertEqual(june1["dials"], 1)
        self.assertEqual(june2["dials"], 1)

    def test_follow_up_once_per_prospect_per_day(self):
        lead = _lead(status_history=[
            {"from_status": "new", "to_status": "contact_engaged", "changed_at": "2026-06-01T14:00:00+00:00"},
            {"from_status": "contact_engaged", "to_status": "dialed", "changed_at": "2026-06-01T16:00:00+00:00"},
            {"from_status": "dialed", "to_status": "contact_engaged", "changed_at": "2026-06-01T18:00:00+00:00"},
        ])
        totals = aggregate_day([lead], [], "2026-06-01", self.TZ)
        self.assertEqual(totals["followups_added"], 1)

    def test_booked_removed_same_day_counts_zero(self):
        lead = _lead(status_history=[
            {"from_status": "contact_engaged", "to_status": "booked", "changed_at": "2026-06-01T10:00:00+00:00"},
            {"from_status": "booked", "to_status": "contact_engaged", "changed_at": "2026-06-01T11:00:00+00:00"},
        ])
        totals = aggregate_day([lead], [], "2026-06-01", self.TZ)
        self.assertEqual(totals["walkthroughs_booked"], 0)

    def test_empty_range_has_zero_rows_per_day_and_header(self):
        rows = aggregate_range([], [], date(2026, 6, 1), date(2026, 6, 3), self.TZ)
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(row["dials"] == 0 for row in rows))
        exported = datetime(2026, 6, 4, 12, 0, tzinfo=timezone.utc)
        csv_bytes = render_activity_csv(rows, scope="me", rep="rep@test", exported_at=exported)
        text = csv_bytes.decode("utf-8")
        self.assertEqual(text.splitlines()[0], ",".join(ACTIVITY_CSV_HEADER))

    def test_team_merge_sums_two_reps(self):
        day = {"dials": 2, "conversations_30s": 1, "followups_added": 1, "walkthroughs_booked": 0}
        other = {"dials": 3, "conversations_30s": 0, "followups_added": 2, "walkthroughs_booked": 1}
        merged = merge_day_totals([day, other])
        self.assertEqual(merged["dials"], 5)
        self.assertEqual(merged["followups_added"], 3)
        self.assertEqual(merged["walkthroughs_booked"], 1)

    def test_team_export_refused_for_non_manager(self):
        class FakeRuntime:
            client = None

        class FakeAccount:
            pass

        account = FakeAccount()
        account.crm = type("C", (), {"snapshot": lambda self: []})()
        account.dial_archive = type("C", (), {"snapshot": lambda self: []})()
        with self.assertRaises(PermissionError):
            build_team_export(
                FakeRuntime(),
                {"role": "rep", "org_id": ""},
                account,
                from_day=date(2026, 6, 1),
                to_day=date(2026, 6, 1),
                tz_name=self.TZ,
                exported_at=datetime.now(timezone.utc),
            )

    def test_sample_csv_shape(self):
        leads = [_lead(call_log=[
            {
                "id": "c1",
                "started_at": "2026-12-08T18:00:00+00:00",
                "connected": True,
                "answered_by": "human",
                "duration_seconds": 45,
            },
        ], status_history=[
            {"from_status": "new", "to_status": "contact_engaged", "changed_at": "2026-12-08T19:00:00+00:00"},
            {"from_status": "contact_engaged", "to_status": "booked", "changed_at": "2026-12-08T20:00:00+00:00"},
        ])]
        rows = aggregate_range(leads, [], date(2026, 12, 8), date(2026, 12, 8), self.TZ)
        body = render_activity_csv(
            rows,
            scope="me",
            rep="max@example.com",
            exported_at=datetime(2026, 12, 9, 17, 31, 4, tzinfo=timezone.utc),
        ).decode("utf-8")
        lines = body.strip().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertIn("2026-12-08", lines[1])
        self.assertIn(",godial,", lines[1])


if __name__ == "__main__":
    unittest.main()