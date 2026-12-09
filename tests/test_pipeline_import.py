import unittest

from features._prospects.csv_import import parse_csv


class PipelineImportTest(unittest.TestCase):
    def test_maps_site_walk_labels(self):
        csv_body = b"Name,Phone,Stage\nA,+12025550101,3\nB,+12025550102,Site Walk\nC,+12025550103,site_walk\n"
        leads, info = parse_csv(csv_body)
        keys = [item["pipeline_status"] for item in leads]
        self.assertEqual(keys[0], "estimating")
        self.assertEqual(keys[1], "site_walk_booked")
        self.assertEqual(keys[2], "site_walk_booked")
        self.assertEqual(info["pipeline_status_counts"].get("site_walk_booked"), 2)


if __name__ == "__main__":
    unittest.main()