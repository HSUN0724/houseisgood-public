import unittest

from scripts.import_crawler_listings import select_import_rows


class ImportCrawlerListingsTests(unittest.TestCase):
    def test_require_address_filters_before_applying_limit(self):
        rows = [
            {"source_listing_id": 1, "full_address": None},
            {"source_listing_id": 2, "full_address": "  "},
            {"source_listing_id": 3, "full_address": "大安區永康街"},
            {"source_listing_id": 4, "full_address": "松山區敦化北路"},
        ]

        selected = select_import_rows(rows, limit=1, require_address=True)

        self.assertEqual([row["source_listing_id"] for row in selected], [3])

    def test_without_require_address_preserves_unlocated_rows(self):
        rows = [
            {"source_listing_id": 1, "full_address": None},
            {"source_listing_id": 2, "full_address": "大安區永康街"},
        ]

        selected = select_import_rows(rows, limit=1)

        self.assertEqual([row["source_listing_id"] for row in selected], [1])


if __name__ == "__main__":
    unittest.main()
