import json
import unittest
from pathlib import Path

from pydantic import ValidationError

from app.schemas import RecommendationResponse


CONTRACT_EXAMPLE = (
    Path(__file__).resolve().parents[1]
    / "contracts"
    / "recommendation-v0.example.json"
)


class RecommendationContractTests(unittest.TestCase):
    def test_example_matches_response_contract(self):
        payload = json.loads(CONTRACT_EXAMPLE.read_text(encoding="utf-8"))

        response = RecommendationResponse.model_validate(payload)

        self.assertEqual(response.score_kind, "quality")
        self.assertEqual(response.items[0].rent, 18000)
        self.assertEqual(response.items[0].evidence, [])
        self.assertEqual(
            response.items[0].rent_comparison.status,
            "insufficient_data",
        )

    def test_rent_cannot_be_added_to_score(self):
        payload = json.loads(CONTRACT_EXAMPLE.read_text(encoding="utf-8"))
        payload["items"][0]["score"]["rent"] = 18000

        with self.assertRaises(ValidationError):
            RecommendationResponse.model_validate(payload)

    def test_unknown_evidence_status_is_rejected(self):
        payload = json.loads(CONTRACT_EXAMPLE.read_text(encoding="utf-8"))
        payload["items"][0]["evidence"] = [
            {"feature": "設備", "status": "missing"}
        ]

        with self.assertRaises(ValidationError):
            RecommendationResponse.model_validate(payload)


if __name__ == "__main__":
    unittest.main()
