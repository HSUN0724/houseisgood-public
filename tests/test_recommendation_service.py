import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.schemas import DataMode, RequirementKey, ScoreKind
from app.services.recommendations import (
    CrawlerListing,
    DatasetError,
    _requirement_status,
    get_recommendations,
)


class RecommendationServiceTests(unittest.TestCase):
    def test_demo_dataset_is_explicitly_marked_and_unscored(self):
        with patch.dict(
            os.environ,
            {"RENTAL_DATA_SOURCE": "file"},
            clear=False,
        ):
            os.environ.pop("RENTAL_LISTINGS_PATH", None)
            result = get_recommendations()

        self.assertEqual(result.data_mode, DataMode.DEMO)
        self.assertGreater(result.total_count, 0)
        self.assertEqual(result.items[0].score.status, "unavailable")
        self.assertEqual(result.items[0].evidence, [])

    def test_crawler_export_search_and_rent_filters(self):
        listings = [
            {
                "source_listing_id": 123,
                "title": "新北獨立套房",
                "source_url": "https://example.invalid/123",
                "pattern_text": "獨立套房",
                "rent": 18000,
                "source": 591,
                "images": [],
            },
            {
                "source_listing_id": 456,
                "title": "台北雅房",
                "source_url": "https://example.invalid/456",
                "pattern_text": "雅房",
                "rent": 12000,
                "source": 591,
                "images": [],
            },
        ]
        with tempfile.TemporaryDirectory() as directory:
            export_path = Path(directory) / "listings.json"
            export_path.write_text(json.dumps(listings), encoding="utf-8")
            with patch.dict(
                os.environ,
                {
                    "RENTAL_DATA_SOURCE": "file",
                    "RENTAL_LISTINGS_PATH": str(export_path),
                },
            ):
                result = get_recommendations(
                    search="套房",
                    location=None,
                    property_type=None,
                    min_rent=15000,
                    max_rent=20000,
                )

        self.assertEqual(result.data_mode, DataMode.CRAWLER_EXPORT)
        self.assertEqual(result.total_count, 1)
        self.assertEqual(result.items[0].listing_id, 123)
        self.assertEqual(result.items[0].source, "591")
        self.assertTrue(result.rent_filter_applied)

    def test_file_mode_filters_by_property_type(self):
        listings = [
            {
                "source_listing_id": 123,
                "title": "房源一",
                "source_url": "https://example.invalid/123",
                "rent": 18000,
                "kind": 2,
                "source": 591,
            },
            {
                "source_listing_id": 456,
                "title": "房源二",
                "source_url": "https://example.invalid/456",
                "rent": 12000,
                "kind": 4,
                "source": 591,
            },
        ]
        with tempfile.TemporaryDirectory() as directory:
            export_path = Path(directory) / "listings.json"
            export_path.write_text(json.dumps(listings), encoding="utf-8")
            with patch.dict(
                os.environ,
                {
                    "RENTAL_DATA_SOURCE": "file",
                    "RENTAL_LISTINGS_PATH": str(export_path),
                },
            ):
                result = get_recommendations(property_type="獨立套房")

        self.assertEqual(result.total_count, 1)
        self.assertEqual(result.items[0].listing_id, 123)
        self.assertEqual(result.items[0].property_type, "獨立套房")

    def test_file_mode_filters_location_by_district_when_address_is_missing(self):
        listings = [
            {
                "source_listing_id": 123,
                "title": "南港捷運站旁兩房",
                "source_url": "https://example.invalid/123",
                "full_address": None,
                "rent": 18000,
                "source": 591,
            },
            {
                "source_listing_id": 456,
                "title": "大安區採光套房",
                "source_url": "https://example.invalid/456",
                "full_address": None,
                "rent": 22000,
                "source": 591,
            },
        ]
        with tempfile.TemporaryDirectory() as directory:
            export_path = Path(directory) / "listings.json"
            export_path.write_text(json.dumps(listings), encoding="utf-8")
            with patch.dict(
                os.environ,
                {
                    "RENTAL_DATA_SOURCE": "file",
                    "RENTAL_LISTINGS_PATH": str(export_path),
                },
            ):
                result = get_recommendations(location="南港區")

        self.assertEqual(result.total_count, 1)
        self.assertEqual(result.items[0].listing_id, 123)

    def test_selected_requirements_keep_only_listings_matching_every_requirement(self):
        listings = [
            {
                "source_listing_id": 100,
                "title": "北投整層住家",
                "source_url": "https://example.invalid/100",
                "rent": 18000,
                "pet_text": "不可養寵物",
                "facility_text": ["陽台"],
                "source": 591,
            },
            {
                "source_listing_id": 200,
                "title": "南港套房",
                "source_url": "https://example.invalid/200",
                "rent": 20000,
                "pet_text": "可養寵物",
                "facility_text": ["冰箱", "冷氣"],
                "source": 591,
            },
            {
                "source_listing_id": 300,
                "title": "中山套房",
                "source_url": "https://example.invalid/300",
                "rent": 22000,
                "source": 591,
            },
            {
                "source_listing_id": 400,
                "title": "大安兩房",
                "source_url": "https://example.invalid/400",
                "rent": 24000,
                "pet_text": "可養寵物",
                "facility_text": ["1陽台"],
                "source": 591,
            },
        ]
        with tempfile.TemporaryDirectory() as directory:
            export_path = Path(directory) / "listings.json"
            export_path.write_text(json.dumps(listings), encoding="utf-8")
            with patch.dict(
                os.environ,
                {
                    "RENTAL_DATA_SOURCE": "file",
                    "RENTAL_LISTINGS_PATH": str(export_path),
                },
            ):
                result = get_recommendations(
                    requirements=[
                        RequirementKey.PET_FRIENDLY,
                        RequirementKey.BALCONY,
                    ]
                )

        self.assertEqual(result.score_kind, ScoreKind.PERSONAL_MATCH)
        self.assertEqual(result.total_count, 1)
        self.assertEqual(result.items[0].listing_id, 400)
        self.assertEqual(
            result.items[0].matched_requirements,
            [RequirementKey.PET_FRIENDLY, RequirementKey.BALCONY],
        )
        self.assertEqual(result.excluded_unmet_count, 1)
        self.assertEqual(result.excluded_unknown_count, 2)
        self.assertIsNone(result.items[0].score.total_score)
        self.assertEqual(
            result.selected_requirements,
            [RequirementKey.PET_FRIENDLY, RequirementKey.BALCONY],
        )

    def test_each_requirement_classifies_explicit_yes_and_no_from_crawler_fields(self):
        cases = {
            RequirementKey.PET_FRIENDLY: (
                {"pet_text": "可養寵物"},
                {"pet_text": "不可養寵物"},
            ),
            RequirementKey.COOKING_ALLOWED: (
                {"cook_text": "可開伙"},
                {"cook_text": "不可開伙"},
            ),
            RequirementKey.BALCONY: (
                {"facility_text": ["2陽台"]},
                {"description": "本房屋無陽台"},
            ),
            RequirementKey.ELEVATOR: (
                {"facility_text": ["電梯"]},
                {"description": "本大樓沒有電梯"},
            ),
            RequirementKey.AIR_CONDITIONING: (
                {"facility_text": ["冷氣"]},
                {"description": "房間不提供冷氣"},
            ),
            RequirementKey.WASHING_MACHINE: (
                {"facility_text": ["洗衣機"]},
                {"description": "未提供洗衣機"},
            ),
            RequirementKey.REFRIGERATOR: (
                {"facility_text": ["冰箱"]},
                {"description": "房內沒有冰箱"},
            ),
            RequirementKey.BED: (
                {"facility_text": ["床"]},
                {"description": "未提供床"},
            ),
            RequirementKey.WARDROBE: (
                {"facility_text": ["衣櫃"]},
                {"description": "不提供衣櫃"},
            ),
            RequirementKey.PARKING: (
                {"facility_text": ["平面車位"]},
                {"description": "本案沒有車位"},
            ),
        }
        for requirement, (yes_fields, no_fields) in cases.items():
            with self.subTest(requirement=requirement):
                yes_listing = CrawlerListing(source_listing_id=1, **yes_fields)
                no_listing = CrawlerListing(source_listing_id=2, **no_fields)
                unknown_listing = CrawlerListing(source_listing_id=3)

                self.assertIs(_requirement_status(yes_listing, requirement), True)
                self.assertIs(_requirement_status(no_listing, requirement), False)
                self.assertIsNone(
                    _requirement_status(unknown_listing, requirement)
                )

    def test_invalid_crawler_export_fails_explicitly(self):
        with tempfile.TemporaryDirectory() as directory:
            export_path = Path(directory) / "invalid.json"
            export_path.write_text('{"not": "an array"}', encoding="utf-8")
            with patch.dict(
                os.environ,
                {
                    "RENTAL_DATA_SOURCE": "file",
                    "RENTAL_LISTINGS_PATH": str(export_path),
                },
            ):
                with self.assertRaises(DatasetError):
                    get_recommendations()

    def test_unknown_data_source_fails_explicitly(self):
        with patch.dict(
            os.environ,
            {"RENTAL_DATA_SOURCE": "unknown"},
        ):
            with self.assertRaises(DatasetError):
                get_recommendations()


if __name__ == "__main__":
    unittest.main()
