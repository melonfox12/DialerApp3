"""Daily Activity Log rules, HTTP surface, and acceptance coverage.

Acceptance map (original prompt):
- 11:58 PM call counts on earlier Eastern day -> test_call_before_eastern_midnight_counts_prior_day
- 29s vs 30s talk -> test_29s_not_conversation_30s_is
- Voicemail / no-answer / busy are dials only -> test_non_connect_dispositions_are_dials_only
- Three redials -> test_three_redials_are_three_dials
- AI agent excluded -> test_ai_agent_excluded_from_dials
- Reschedule walk does not add a walk -> test_walk_reschedule_does_not_add_walk_count
- Walk booked without call (lead card) -> test_walk_backfill_from_booked_at
- Edited disposition updates counts -> test_followup_count_changes_when_event_added
- Detail summary matches log row -> test_day_actions_summary_matches_aggregate_day
- Row / day / range export same counts -> test_single_day_export_matches_aggregate_row, test_range_export_rows_match_aggregate_per_day
- CSV format -> test_csv_format, test_csv_omits_all_zero_days
- Walk 24h expiry / rebook -> test_walk_expires_after_24h_past_scheduled, test_rebook_within_active_walk_still_one
- Day actions HTTP -> ActivityDayActionsHttpTests.test_get_day_actions_json
- Activity emit failure does not break status -> test_set_status_survives_missing_activity_store
"""

import json
import os
import tempfile
import unittest
from datetime import date

from features._prospects.activity_events import (
    new_callback_event,
    new_walk_booked_event,
    new_walk_rescheduled_event,
)
from features.daily_activity import render_activity_csv
from features.prospects import ProspectStore
from shared import activity_rules
from shared.activity_rules import (
    ACTIVITY_CSV_COLUMNS,
    aggregate_day,
    counts_as_conversation,
    day_actions,
    prospect_has_active_walk,
    stats_reliable_from,
)
from tests.local_server import LocalServers


def _lead(lead_id="p1", **extra):
    base = {"id": lead_id, "phone": "+12025550101", "status_history": [], "call_log": []}
    base.update(extra)
    return base


def _dial_records(leads, archived=None):
    from features._prospects.dial_records import collect_active_dial_records
    return activity_rules.filter_human_dial_records(collect_active_dial_records(leads, archived or []))


class BrokenActivityEventsStore:
    def snapshot(self):
        return []

    def append(self, _event):
        raise OSError("Supabase HTTP 404: activity_events does not exist")


class DailyActivityAggregationTests(unittest.TestCase):
    TZ = "America/New_York"

    def test_29s_not_conversation_30s_is(self):
        short = {"connected": True, "answered_by": "human", "duration_seconds": 29, "dial_source": "human"}
        exact = {"connected": True, "answered_by": "human", "duration_seconds": 30, "dial_source": "human"}
        self.assertFalse(counts_as_conversation(short))
        self.assertTrue(counts_as_conversation(exact))

    def test_call_before_eastern_midnight_counts_prior_day(self):
        # 11:58 PM Eastern on Dec 8, 2026 = 2026-12-09T04:58:00Z
        leads = [_lead(call_log=[
            {
                "id": "late",
                "started_at": "2026-12-09T04:58:00+00:00",
                "dial_source": "human",
                "connected": True,
                "answered_by": "human",
                "duration_seconds": 5,
            },
        ])]
        dials = _dial_records(leads)
        dec8 = aggregate_day(leads, [], [], "2026-12-08", self.TZ, dial_records=dials)
        dec9 = aggregate_day(leads, [], [], "2026-12-09", self.TZ, dial_records=dials)
        self.assertEqual(dec8["dials"], 1)
        self.assertEqual(dec9["dials"], 0)

    def test_non_connect_dispositions_are_dials_only(self):
        day = "2026-06-01"
        leads = [_lead(call_log=[
            {"id": "vm", "started_at": "2026-06-01T15:00:00+00:00", "connected": False, "answered_by": "voicemail", "duration_seconds": 120, "dial_source": "human"},
            {"id": "na", "started_at": "2026-06-01T15:05:00+00:00", "connected": False, "answered_by": "no_answer", "duration_seconds": 0, "dial_source": "human"},
            {"id": "bz", "started_at": "2026-06-01T15:10:00+00:00", "connected": False, "answered_by": "busy", "duration_seconds": 0, "dial_source": "human"},
        ])]
        dials = _dial_records(leads)
        totals = aggregate_day(leads, [], [], day, self.TZ, dial_records=dials)
        self.assertEqual(totals["dials"], 3)
        self.assertEqual(totals["conversations_30s"], 0)

    def test_three_redials_are_three_dials(self):
        day = "2026-06-01"
        leads = [_lead(call_log=[
            {"id": "1", "started_at": "2026-06-01T14:00:00+00:00", "dial_source": "human", "duration_seconds": 0},
            {"id": "2", "started_at": "2026-06-01T14:05:00+00:00", "dial_source": "human", "duration_seconds": 0},
            {"id": "3", "started_at": "2026-06-01T14:10:00+00:00", "dial_source": "human", "duration_seconds": 0},
        ])]
        dials = _dial_records(leads)
        totals = aggregate_day(leads, [], [], day, self.TZ, dial_records=dials)
        self.assertEqual(totals["dials"], 3)

    def test_ai_agent_excluded_from_dials(self):
        day = "2026-06-01"
        leads = [_lead(call_log=[
            {"id": "a", "started_at": "2026-06-01T15:00:00+00:00", "dial_source": "human", "duration_seconds": 0},
            {"id": "b", "started_at": "2026-06-01T15:01:00+00:00", "dial_source": "ai_agent", "duration_seconds": 0},
        ])]
        dials = _dial_records(leads)
        totals = aggregate_day(leads, [], [], day, self.TZ, dial_records=dials)
        self.assertEqual(totals["dials"], 1)

    def test_walk_reschedule_does_not_add_walk_count(self):
        day = "2026-12-09"
        events = [
            new_walk_booked_event("p1", f"{day}T10:00:00+00:00", disposition="site_walk_booked", scheduled_until=f"{day}T14:00:00+00:00"),
            new_walk_rescheduled_event("p1", f"{day}T11:00:00+00:00", disposition="site_walk_booked", scheduled_until=f"{day}T16:00:00+00:00"),
        ]
        totals = aggregate_day([_lead()], [], events, day, self.TZ, dial_records=[])
        self.assertEqual(totals["walkthroughs_booked"], 1)

    def test_walk_expires_after_24h_past_scheduled(self):
        scheduled = "2026-12-10T14:00:00+00:00"
        events = [
            new_walk_booked_event("p1", "2026-12-09T10:00:00+00:00", disposition="site_walk_booked", scheduled_until=scheduled),
        ]
        self.assertTrue(prospect_has_active_walk(events, at_iso="2026-12-10T20:00:00+00:00"))
        self.assertFalse(prospect_has_active_walk(events, at_iso="2026-12-12T15:00:00+00:00"))

    def test_second_walk_after_expiry_counts_twice(self):
        events = [
            new_walk_booked_event("p1", "2026-12-09T10:00:00+00:00", disposition="site_walk_booked", scheduled_until="2026-12-10T14:00:00+00:00"),
            new_walk_booked_event("p1", "2026-12-12T10:00:00+00:00", disposition="site_walk_booked", scheduled_until="2026-12-13T14:00:00+00:00"),
        ]
        d9 = aggregate_day([_lead()], [], events, "2026-12-09", self.TZ, dial_records=[])
        d12 = aggregate_day([_lead()], [], events, "2026-12-12", self.TZ, dial_records=[])
        self.assertEqual(d9["walkthroughs_booked"], 1)
        self.assertEqual(d12["walkthroughs_booked"], 1)

    def test_rebook_within_active_walk_still_one(self):
        self.assertFalse(prospect_has_active_walk([], at_iso="2026-12-09T12:00:00+00:00"))
        events = [
            new_walk_booked_event("p1", "2026-12-09T10:00:00+00:00", disposition="site_walk_booked", scheduled_until="2026-12-10T14:00:00+00:00"),
        ]
        self.assertTrue(prospect_has_active_walk(events, at_iso="2026-12-09T18:00:00+00:00"))
        events.append(new_walk_rescheduled_event("p1", "2026-12-09T18:00:00+00:00", disposition="site_walk_booked", scheduled_until="2026-12-10T16:00:00+00:00"))
        totals = aggregate_day([_lead()], [], events, "2026-12-09", self.TZ, dial_records=[])
        self.assertEqual(totals["walkthroughs_booked"], 1)

    def test_followup_count_changes_when_event_added(self):
        day = stats_reliable_from().isoformat()
        leads = [_lead()]
        before = aggregate_day(leads, [], [], day, self.TZ, dial_records=[])
        self.assertEqual(before["followups_added"], 0)
        events = [new_callback_event("p1", f"{day}T15:00:00+00:00", scheduled_until=f"{day}T18:00:00+00:00")]
        after = aggregate_day(leads, [], events, day, self.TZ, dial_records=[])
        self.assertEqual(after["followups_added"], 1)

    def test_day_actions_summary_matches_aggregate_day(self):
        day = "2026-12-08"
        leads = [_lead(call_log=[
            {"id": "c1", "started_at": "2026-12-08T18:00:00+00:00", "connected": True, "answered_by": "human", "duration_seconds": 45, "dial_source": "human"},
        ], booked_at="2026-12-08T20:00:00+00:00", status="booked")]
        dials = _dial_records(leads)
        summary = aggregate_day(leads, [], [], day, self.TZ, dial_records=dials)
        actions = day_actions(leads, [], [], day, self.TZ, dial_records=dials)
        self.assertEqual(summary["dials"], sum(1 for row in actions if "dial" in (row.get("badges") or [])))
        self.assertEqual(summary["conversations_30s"], sum(1 for row in actions if "conversation" in (row.get("badges") or [])))

    def test_range_export_rows_match_aggregate_per_day(self):
        from datetime import date as date_cls
        leads = [_lead(call_log=[
            {"id": "a", "started_at": "2026-12-08T18:00:00+00:00", "dial_source": "human", "duration_seconds": 0},
            {"id": "b", "started_at": "2026-12-09T18:00:00+00:00", "dial_source": "human", "duration_seconds": 0},
        ])]
        dials = _dial_records(leads)
        rows = activity_rules.aggregate_range(
            leads, [], [], date_cls(2026, 12, 8), date_cls(2026, 12, 9), self.TZ, dial_records=dials,
        )
        by_date = {row["date"]: row for row in rows}
        csv_lines = render_activity_csv(rows).decode("utf-8").strip().split("\n")[1:]
        self.assertEqual(len(csv_lines), 2)
        for line in csv_lines:
            parts = line.split(",")
            row = by_date[parts[0]]
            self.assertEqual(int(parts[1]), row["dials"])

    def test_single_day_export_matches_aggregate_row(self):
        day = date(2026, 12, 8)
        leads = [_lead(call_log=[
            {"id": "c1", "started_at": "2026-12-08T18:00:00+00:00", "connected": True, "answered_by": "human", "duration_seconds": 45, "dial_source": "human"},
        ])]
        dials = _dial_records(leads)
        row = aggregate_day(leads, [], [], day.isoformat(), self.TZ, dial_records=dials)
        csv = render_activity_csv([row]).decode("utf-8").strip().split("\n")
        self.assertEqual(csv[0], ",".join(ACTIVITY_CSV_COLUMNS))
        parts = csv[1].split(",")
        self.assertEqual(parts[0], "2026-12-08")
        self.assertEqual(int(parts[1]), row["dials"])
        self.assertEqual(int(parts[2]), row["conversations_30s"])

    def test_walk_backfill_from_booked_at(self):
        leads = [_lead(booked_at="2026-12-08T20:00:00+00:00", status="booked")]
        totals = aggregate_day(leads, [], [], "2026-12-08", self.TZ, dial_records=[])
        self.assertEqual(totals["walkthroughs_booked"], 1)

    def test_csv_format(self):
        rows = [{
            "date": "2026-12-08",
            "dials": 42,
            "conversations_30s": 5,
            "followups_added": 3,
            "walkthroughs_booked": 0,
        }, {
            "date": "2026-12-09",
            "dials": 64,
            "conversations_30s": 7,
            "followups_added": 4,
            "walkthroughs_booked": 1,
        }]
        body = render_activity_csv(rows)
        self.assertFalse(body.startswith(b"\xef\xbb\xbf"))
        text = body.decode("utf-8")
        lines = text.strip().split("\n")
        self.assertEqual(lines[0], ",".join(ACTIVITY_CSV_COLUMNS))
        for line in lines[1:]:
            parts = line.split(",")
            self.assertEqual(len(parts), 5)
            self.assertRegex(parts[0], r"^\d{4}-\d{2}-\d{2}$")
            for value in parts[1:]:
                self.assertRegex(value, r"^\d+$")

    def test_csv_omits_all_zero_days(self):
        rows = [
            {"date": "2026-12-08", "dials": 1, "conversations_30s": 0, "followups_added": 0, "walkthroughs_booked": 0},
            {"date": "2026-12-09", "dials": 0, "conversations_30s": 0, "followups_added": 0, "walkthroughs_booked": 0},
        ]
        text = render_activity_csv(rows).decode("utf-8")
        self.assertEqual(len(text.strip().split("\n")), 2)

    def test_set_status_survives_missing_activity_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            crm_path = os.path.join(tmp, "crm.json")
            crm = ProspectStore(crm_path, activity_events=BrokenActivityEventsStore())
            lead = crm.add_lead({"contact_name": "A", "phone": "+12025550102", "company": "Co"})
            updated = crm.set_status(lead["id"], "dialed", disposition="no_answer")
            self.assertEqual(updated["status"], "dialed")


class ActivityDayActionsHttpTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.servers = LocalServers(self._tmp.name).start()

    def tearDown(self):
        self.servers.stop()
        self._tmp.cleanup()

    def json_request(self, method, path, payload=None):
        body = None if payload is None else json.dumps(payload)
        headers = {"Content-Type": "application/json"} if body is not None else None
        status, raw, _content_type = self.servers.request(
            self.servers.app_base, method, path, body, headers,
        )
        data = json.loads(raw.decode("utf-8")) if raw else None
        return status, data

    def test_get_day_actions_json(self):
        status, payload = self.json_request("GET", "/api/activity/days/2026-12-09/actions")
        self.assertEqual(status, 200)
        self.assertEqual(payload.get("date"), "2026-12-09")
        self.assertIn("summary", payload)
        self.assertIn("actions", payload)
        self.assertIn("followup_tracking_reliable", payload)
        summary = payload["summary"]
        for key in ACTIVITY_CSV_COLUMNS[1:]:
            self.assertIn(key, summary)


if __name__ == "__main__":
    unittest.main()