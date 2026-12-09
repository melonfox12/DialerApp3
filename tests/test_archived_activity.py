"""Archived prospects stay in daily activity materialization."""

import tempfile
import unittest
from pathlib import Path

from features._prospects.activity_events import LocalActivityEventsStore
from features._prospects.dial_records import collect_active_dial_records
from features.daily_activity import _materialize
from features.prospects import ProspectStore
from shared import activity_rules
from shared.activity_rules import aggregate_day
from shared.infra import utc_now


class _Account:
    def __init__(self, crm, activity_events):
        self.crm = crm
        self.dial_archive = type("A", (), {"snapshot": lambda self: []})()
        self.activity_events = activity_events


class ArchivedActivityTests(unittest.TestCase):
    def test_disqualify_keeps_todays_dial_in_totals(self):
        with tempfile.TemporaryDirectory() as directory:
            crm_path = Path(directory) / "crm"
            events = LocalActivityEventsStore(crm_path)
            crm = ProspectStore(crm_path, activity_events=events)
            day = utc_now().astimezone().date().isoformat()
            started = f"{day}T15:00:00-05:00"
            crm.leads = [{
                "id": "p1",
                "phone": "+12025550101",
                "status": "new",
                "pipeline_status": "lead",
                "call_log": [{
                    "id": "c1",
                    "started_at": started,
                    "ended_at": started,
                    "connected": True,
                    "answered_by": "human",
                    "duration_seconds": 35,
                    "dial_source": "human",
                }],
                "status_history": [],
            }]
            crm.save()
            account = _Account(crm, events)
            leads, archive, events, _dial = _materialize(account)
            dial_records = activity_rules.filter_human_dial_records(collect_active_dial_records(leads, archive))
            before = aggregate_day(leads, archive, events, day, "America/New_York", dial_records=dial_records)["dials"]
            lead = crm.snapshot()[0]
            crm.leads[0]["archived_at"] = utc_now().isoformat()
            crm.leads[0]["lost_reason"] = "Disqualified"
            crm.save()
            self.assertEqual(crm.snapshot(), [])
            leads, archive, events, _dial = _materialize(account)
            dial_records = activity_rules.filter_human_dial_records(collect_active_dial_records(leads, archive))
            after = aggregate_day(leads, archive, events, day, "America/New_York", dial_records=dial_records)["dials"]
            self.assertEqual(before, 1)
            self.assertEqual(after, 1)
            conv_before = aggregate_day(
                leads, archive, events, day, "America/New_York", dial_records=dial_records,
            )["conversations_30s"]
            leads, archive, events, _dial = _materialize(account)
            dial_records = activity_rules.filter_human_dial_records(collect_active_dial_records(leads, archive))
            conv_after = aggregate_day(
                leads, archive, events, day, "America/New_York", dial_records=dial_records,
            )["conversations_30s"]
            self.assertEqual(conv_before, 1)
            self.assertEqual(conv_after, 1)


class ImportDedupeArchivedTests(unittest.TestCase):
    def test_csv_import_skips_archived_phone(self):
        with tempfile.TemporaryDirectory() as directory:
            crm = ProspectStore(Path(directory) / "crm")
            crm.leads = [{
                "id": "a",
                "phone": "+12025550199",
                "company": "Old",
                "contact_name": "Old",
                "status": "closed",
                "archived_at": utc_now().isoformat(),
                "lost_reason": "Price",
            }]
            crm.save()
            csv_body = b"Phone,Company\n+12025550199,New Co\n"
            info = crm.add_csv(csv_body)
            self.assertEqual(info["duplicates"], 1)
            self.assertEqual(info["added"], 0)


if __name__ == "__main__":
    unittest.main()