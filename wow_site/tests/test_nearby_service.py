"""Nominatim 周邊查詢的純函式與 service 測試（不需資料庫）。"""

from types import SimpleNamespace

from backend.services import youbike_nearby
from backend.services.nearby_service import (
    PlaceNearbyService,
    nearby_places,
    place_payload,
)


def place(
    place_id: int,
    name: str,
    brand: str,
    label: str,
    kind: str,
    latitude: float,
    longitude: float,
) -> SimpleNamespace:
    return SimpleNamespace(
        id=place_id,
        name=name,
        brand=brand,
        label=label,
        kind=kind,
        latitude=latitude,
        longitude=longitude,
    )


MCDONALD_NEAR = place(
    1, "麥當勞 台北復興店", "麥當勞", "速食 速食店", "amenity:fast_food", 25.033, 121.543
)
MCDONALD_FAR = place(
    2, "麥當勞 板橋店", "麥當勞", "速食 速食店", "amenity:fast_food", 25.013, 121.463
)
GAS = place(
    3, "中油大安站", "中油", "加油站", "amenity:fuel", 25.034, 121.544
)
GAS_AND_MCDONALD = place(
    4, "麥當勞加油站店", "麥當勞", "加油站 速食", "amenity:fast_food", 25.035, 121.545
)


DISTRICT_PLACES = {
    "大安區": (MCDONALD_NEAR, GAS, GAS_AND_MCDONALD),
    "板橋區": (MCDONALD_FAR,),
}


class FakePlaceRepository:
    def matching(self, keyword: str):
        return [
            item
            for item in (MCDONALD_NEAR, MCDONALD_FAR, GAS, GAS_AND_MCDONALD)
            if keyword in item.name or keyword in item.label
        ]

    def matching_in_district(self, keyword: str, district: str):
        return [
            item
            for item in DISTRICT_PLACES.get(district, ())
            if keyword in item.name or keyword in item.label
        ]

    def district_exists(self, district: str) -> bool:
        return district in DISTRICT_PLACES

    def ids_in_district(self, points, district):
        return {point_id for point_id, _latitude, _longitude in points}


class FakeListingRepository:
    def rows_for(self, listing_ids, include_delisted=False):
        listings = {
            1: SimpleNamespace(
                id=1,
                title="大安區套房",
                latitude=25.033,
                longitude=121.543,
            )
        }
        return [
            (listings[listing_id], SimpleNamespace(district="大安區"), True)
            for listing_id in listing_ids
            if listing_id in listings
        ]


def service() -> PlaceNearbyService:
    return PlaceNearbyService(FakePlaceRepository(), FakeListingRepository())


def test_nearby_places_filters_radius_and_sorts() -> None:
    found = nearby_places([MCDONALD_NEAR, MCDONALD_FAR], 25.033, 121.543, 500)

    assert [item[1].name for item in found] == ["麥當勞 台北復興店"]


def test_place_payload_uses_null_brand_when_empty() -> None:
    payload = place_payload(
        SimpleNamespace(
            name="測試店", brand="", label="便利商店", kind="shop:convenience"
        ),
        120,
    )

    assert payload["brand"] is None
    assert payload["distance_m"] == 120


def test_query_groups_multiple_keywords_and_dedupes() -> None:
    result = service().query(
        listing_ids=[1],
        places=["麥當勞", "加油站"],
        radius_m=500,
    )

    queries = result["listings"][0]["queries"]
    assert [item["query"] for item in queries] == ["麥當勞", "加油站"]
    # 「麥當勞加油站店」同時命中兩個關鍵字，只留在第一個。
    assert [item["name"] for item in queries[0]["places"]] == [
        "麥當勞 台北復興店",
        "麥當勞加油站店",
    ]
    assert [item["name"] for item in queries[1]["places"]] == ["中油大安站"]


def test_query_reports_unavailable_listing() -> None:
    result = service().query(listing_ids=[999], places=["麥當勞"])

    assert result["listings"] == [{"id": 999, "available": False}]


def test_query_district_groups_keywords_without_distance() -> None:
    result = service().query(districts=["大安區"], places=["麥當勞", "加油站"])

    district = result["districts"][0]
    assert district["available"] is True
    assert [item["query"] for item in district["queries"]] == ["麥當勞", "加油站"]
    # 「麥當勞加油站店」同時命中兩個關鍵字，只留在第一個。
    assert [item["name"] for item in district["queries"][0]["places"]] == [
        "麥當勞 台北復興店",
        "麥當勞加油站店",
    ]
    assert [item["name"] for item in district["queries"][1]["places"]] == ["中油大安站"]
    assert "distance_m" not in district["queries"][0]["places"][0]


def test_query_district_accepts_multiple_districts() -> None:
    result = service().query(districts=["大安區", "板橋區"], places=["麥當勞"])

    assert [item["district"] for item in result["districts"]] == ["大安區", "板橋區"]
    assert result["districts"][1]["queries"][0]["total"] == 1


def test_query_reports_missing_district_boundary() -> None:
    result = service().query(districts=["淡水區"], places=["麥當勞"])

    assert result["districts"] == [
        {"district": "淡水區", "available": False, "queries": []}
    ]


def _youbike_place() -> youbike_nearby.YouBikePlace:
    return youbike_nearby.YouBikePlace(
        id="youbike-1",
        name="捷運大安站",
        brand=None,
        label="YouBike",
        kind="youbike",
        latitude=25.033,
        longitude=121.543,
    )


def test_query_listing_supports_youbike(monkeypatch) -> None:
    monkeypatch.setattr(youbike_nearby, "places", lambda: [_youbike_place()])

    result = service().query(listing_ids=[1], places=["YouBike"], radius_m=500)

    item = result["listings"][0]["queries"][0]
    assert item["total"] == 1
    assert item["places"][0]["name"] == "捷運大安站"
    assert item["places"][0]["label"] == "YouBike"
    assert item["error"] is None


def test_query_district_supports_youbike(monkeypatch) -> None:
    monkeypatch.setattr(youbike_nearby, "places", lambda: [_youbike_place()])

    result = service().query(districts=["大安區"], places=["YouBike"])

    item = result["districts"][0]["queries"][0]
    assert item["total"] == 1
    assert item["places"][0]["name"] == "捷運大安站"


def test_query_reports_youbike_source_error(monkeypatch) -> None:
    def fail():
        raise RuntimeError("down")

    monkeypatch.setattr(youbike_nearby, "places", fail)

    result = service().query(listing_ids=[1], places=["YouBike"])

    item = result["listings"][0]["queries"][0]
    assert item["total"] == 0
    assert item["error"] == "YouBike 資料暫時無法取得"
