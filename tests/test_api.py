import unittest
from unittest.mock import patch

from fastapi import HTTPException

from app.api import recommendations


class RecommendationApiTests(unittest.TestCase):
    def test_recommendations_endpoint_returns_response_contract(self):
        with patch.dict(
            "os.environ",
            {"RENTAL_DATA_SOURCE": "file"},
        ):
            response = recommendations(
                search=None,
                location=None,
                property_type=None,
                requirements=[],
                min_rent=15000,
                max_rent=20000,
                limit=20,
            )

        self.assertEqual(response.total_count, 1)
        self.assertEqual(response.items[0].rent, 18000)
        self.assertTrue(response.rent_filter_applied)

    def test_reversed_rent_range_is_rejected(self):
        with self.assertRaises(HTTPException) as context:
            recommendations(
                search=None,
                location=None,
                property_type=None,
                requirements=[],
                min_rent=20000,
                max_rent=15000,
                limit=20,
            )

        self.assertEqual(context.exception.status_code, 422)


if __name__ == "__main__":
    unittest.main()
