import json
from collections import Counter
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "frontend" / "data" / "nimby.json"
CATEGORIES = {
    "gas_station", "funeral", "incinerator", "waste", "fire_station", "religion", "hospital",
}


def load() -> list[dict]:
    return json.loads(DATA.read_text(encoding="utf-8"))


def test_ids_are_unique_and_categories_known():
    rows = load()
    assert len({row["id"] for row in rows}) == len(rows)
    assert {row["category"] for row in rows} <= CATEGORIES


def test_all_points_are_inside_the_dual_city_bbox():
    for row in load():
        assert 24.6 <= row["lat"] <= 25.35, row
        assert 121.20 <= row["lng"] <= 122.05, row


def test_new_taipei_and_hospitals_are_included():
    rows = load()
    counts = Counter(row["category"] for row in rows)
    assert counts["hospital"] >= 55
    assert counts["fire_station"] >= 77
    assert counts["gas_station"] >= 105
    assert counts["incinerator"] == 6
    assert counts["waste"] >= 4
    assert any(row["address"].startswith("新北市") for row in rows)
