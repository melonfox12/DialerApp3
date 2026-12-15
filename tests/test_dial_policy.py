import unittest
from datetime import timedelta

from shared.dial_policy import (
    apply_dial_cap_to_lead,
    dialed_recently,
    dial_cap_reached,
    open_dial_lead_ids,
    pool_leads,
    prospect_dial_target,
    repair_dial_status_for_lead,
    resolve_pool_status,
    should_dial_alt_phone,
    unique_business_types,
)
from shared.infra import utc_now


def lead(**fields):
    base = {
        "id": "p1",
        "contact_name": "Ada",
        "company": "Shop",
        "phone": "+12025550123",
        "timezone": "Eastern",
        "status": "new",
        "scheduled_until": None,
        "transcript": [],
        "call_log": [],
        "category": "pest control",
    }
    base.update(fields)
    return base


def no_pickup_entry(*, dial_line="main", dialed_phone=""):
    return {
        "id": "log-1",
        "started_at": "2026-01-01T12:00:00+00:00",
        "ended_at": "2026-01-01T12:00:30+00:00",
        "answered_by": "no_answer",
        "connected": False,
        "dial_line": dial_line,
        "dialed_phone": dialed_phone,
    }


class DialPolicyTests(unittest.TestCase):
    def test_alt_phone_after_two_main_no_pickups(self):
        row = lead(
            phone="+12025550123",
            alt_phone="+12025550999",
            call_log=[
                no_pickup_entry(dial_line="main", dialed_phone="+12025550123"),
                no_pickup_entry(dial_line="main", dialed_phone="+12025550123"),
            ],
        )
        self.assertTrue(should_dial_alt_phone(row))
        phone, line = prospect_dial_target(row)
        self.assertEqual(line, "alt")
        self.assertEqual(phone, "+12025550999")

    def test_stays_on_main_after_one_no_pickup(self):
        row = lead(
            alt_phone="+12025550999",
            call_log=[no_pickup_entry(dial_line="main", dialed_phone="+12025550123")],
        )
        self.assertFalse(should_dial_alt_phone(row))
        phone, line = prospect_dial_target(row)
        self.assertEqual(line, "main")
        self.assertEqual(phone, "+12025550123")

    def test_connect_resets_alt_switch(self):
        row = lead(
            alt_phone="+12025550999",
            call_log=[
                no_pickup_entry(),
                {"ended_at": "2026-01-01T13:00:00+00:00", "answered_by": "human", "connected": True, "dial_line": "main"},
            ],
        )
        self.assertFalse(should_dial_alt_phone(row))

    def test_pool_respects_business_type_filter(self):
        rows = [
            lead(id="pest", category="pest control", contact_name="Pest Co"),
            lead(id="hvac", category="HVAC", contact_name="Cool Co", phone="+12025550124"),
        ]
        all_pool = pool_leads(rows, pool_status="new", busy_ids=set(), now=utc_now())
        self.assertEqual({item["id"] for item in all_pool}, {"pest", "hvac"})
        pest_pool = pool_leads(
            rows, pool_status="new", busy_ids=set(), now=utc_now(), selected_business_type="pest control",
        )
        self.assertEqual([item["id"] for item in pest_pool], ["pest"])
        hvac_pool = pool_leads(
            rows, pool_status="new", busy_ids=set(), now=utc_now(), selected_business_type="hvac",
        )
        self.assertEqual([item["id"] for item in hvac_pool], ["hvac"])

    def test_unique_business_types_from_crm(self):
        rows = [
            lead(category="Plumbing"),
            lead(id="b", category="HVAC", phone="+12025550125"),
            lead(id="c", category="plumbing", phone="+12025550126"),
        ]
        self.assertEqual(unique_business_types(rows), ["HVAC", "Plumbing"])

    def test_new_pool_includes_static_callbacks_not_timed(self):
        now = utc_now()
        rows = [
            lead(id="new1", contact_name="New Person", company="Alpha Co", phone="+12025550121"),
            lead(
                id="cb_ready",
                contact_name="Callback Ready",
                company="Beta Co",
                status="dialed",
                scheduled_until=None,
                phone="+12025550122",
            ),
            lead(
                id="cb_wait",
                contact_name="Callback Waiting",
                company="Gamma Co",
                status="dialed",
                scheduled_until=(now + timedelta(hours=1)).isoformat(),
                phone="+12025550123",
            ),
        ]
        pool_ids = {item["id"] for item in pool_leads(rows, pool_status="new", busy_ids=set(), now=now)}
        self.assertEqual(pool_ids, {"new1"})
        callback_ids = {item["id"] for item in pool_leads(rows, pool_status="callbacks", busy_ids=set(), now=now)}
        self.assertEqual(callback_ids, {"cb_ready"})

    def test_pool_respects_callbacks_mode(self):
        rows = [
            lead(id="n", status="new", contact_name="New Person"),
            lead(
                id="cb",
                status="dialed",
                contact_name="Callback Person",
                phone="+12025550124",
                scheduled_until=None,
            ),
        ]
        new_pool = pool_leads(rows, pool_status="new", busy_ids=set(), now=utc_now())
        callback_pool = pool_leads(rows, pool_status="callbacks", busy_ids=set(), now=utc_now())
        self.assertEqual([item["id"] for item in new_pool], ["n"])
        self.assertEqual([item["id"] for item in callback_pool], ["cb"])

    def test_fifth_dial_cap_without_live_contact(self):
        row = lead()
        for index in range(5):
            row["call_log"].append({"id": f"d{index}", "started_at": f"2026-01-0{index + 1}T12:00:00+00:00"})
        self.assertTrue(dial_cap_reached(row))
        self.assertTrue(apply_dial_cap_to_lead(row))
        self.assertEqual(row["status"], "disqualified")

    def test_repair_wrong_disqualified_to_new(self):
        row = lead(status="disqualified", call_log=[{"id": "d1", "started_at": "2026-01-01T12:00:00+00:00"}])
        self.assertEqual(repair_dial_status_for_lead(row), "new")

    def test_no_pickup_stays_out_of_pool_for_four_hours(self):
        from shared.vocabulary import NO_ANSWER_COOLDOWN_HOURS

        now = utc_now()
        row = lead(call_log=[{
            "id": "d1",
            "started_at": (now - timedelta(hours=1)).isoformat(),
            "answered_by": "no_answer",
        }])
        self.assertTrue(dialed_recently(row, now))
        row["call_log"][0]["started_at"] = (now - timedelta(hours=NO_ANSWER_COOLDOWN_HOURS + 1)).isoformat()
        self.assertFalse(dialed_recently(row, now))

    def test_in_progress_dial_uses_two_hour_retry_window(self):
        now = utc_now()
        row = lead(call_log=[{
            "id": "d1",
            "started_at": (now - timedelta(hours=1)).isoformat(),
            "answered_by": "",
            "ended_at": "",
        }])
        self.assertTrue(dialed_recently(row, now))
        self.assertEqual(open_dial_lead_ids([row]), {"p1"})
        self.assertEqual(pool_leads([row], pool_status="new", busy_ids={"p1"}, now=now), [])

    def test_resolve_pool_status_defaults_unknown(self):
        self.assertEqual(resolve_pool_status("booked"), "new")


if __name__ == "__main__":
    unittest.main()