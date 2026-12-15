import unittest

from features._prospects.csv_import import parse_csv
from shared.prospect_tags import normalize_buyer_type_value, normalize_town_value, map_tag_csv_header


class ProspectTagsTest(unittest.TestCase):
    def test_csv_category_headers(self):
        self.assertEqual(map_tag_csv_header("Tier"), "lead_tier")
        self.assertEqual(map_tag_csv_header("Town"), "town")
        self.assertEqual(map_tag_csv_header("Buyer Type"), "buyer_type")

    def test_import_applies_tags(self):
        csv_body = (
            b"Name,Phone,Tier,Town,Buyer Type\n"
            b"Tag Test,+12025559101,A,Suffield,PM\n"
        )
        leads, _info = parse_csv(csv_body)
        self.assertEqual(len(leads), 1)
        row = leads[0]
        self.assertEqual(row["lead_tier"], "A")
        self.assertEqual(row["town"], "Suffield")
        self.assertEqual(row["buyer_type"], "pm")

    def test_normalizers(self):
        self.assertEqual(normalize_town_value("  enfield "), "Enfield")
        self.assertEqual(normalize_buyer_type_value("owner-builder"), "owner_builder")
        self.assertEqual(normalize_buyer_type_value("Superintendent"), "super")


if __name__ == "__main__":
    unittest.main()