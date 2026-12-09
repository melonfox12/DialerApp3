import unittest

from features._prospects.csv_import import parse_csv


class PipelineImportTest(unittest.TestCase):
    def test_stage_column_maps_variants(self):
        csv_body = b"Name,Phone,Stage\nA,+12025550101,3\nB,+12025550102,Site Walk\nC,+12025550103,site_walk\n"
        leads, info = parse_csv(csv_body)
        self.assertEqual(len(leads), 3)
        keys = [lead["pipeline_status"] for lead in leads]
        self.assertEqual(keys, ["site_walk", "site_walk", "site_walk"])
        self.assertEqual(info["pipeline_status_counts"].get("site_walk"), 3)

    def test_blank_stage_defaults_to_lead(self):
        csv_body = b"Name,Phone,Stage\nA,+12025550101,\nB,+12025550102,unknown_step\n"
        leads, info = parse_csv(csv_body)
        self.assertTrue(all(lead["pipeline_status"] == "lead" for lead in leads))
        self.assertEqual(info["pipeline_status_defaulted"], 2)


if __name__ == "__main__":
    unittest.main()