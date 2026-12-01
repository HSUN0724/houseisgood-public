"""嫌惡設施查詢的純函式與 service 測試（不需資料庫）。"""

from types import SimpleNamespace

from backend.services.nimby_service import (
    NimbyService,
    category_counts,
    nearby_sites,
    sites_in_districts,
)


def site(
    site_id: str,
    category: str,
    name: str,
    address: str,
    latitude: float,
    longitude: float,
) -> SimpleNamespace:
    return SimpleNamespace(
        id=site_id,
        category=category,
        name=name,
        subtype=category,
        address=address,
        latitude=latitude,
        longitude=longitude,
    )


SITES = [
    site("religion-1", "religion", "近寺", "臺北市大安區近路1號", 25.033, 121.543),
    site("gas-1", "gas_station", "遠加油站", "臺北市大安區遠路1號", 25.043, 121.543),
    site("hospital-1", "hospital", "板橋醫院", "新北市板橋區測試路1號", 25.013, 121.463),
]


class FakeNimbyRepository:
    def all(self):
        return SITES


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


def service() -> NimbyService:
    return NimbyService(FakeNimbyRepository(), FakeListingRepository())


def test_nearby_sites_filters_radius_and_sorts() -> None:
    found = nearby_sites(SITES, 25.033, 121.543, 500)

    assert [item[1].name for item in found] == ["近寺"]
    assert round(found[0][0]) == 0


def test_nearby_sites_filters_category() -> None:
    found = nearby_sites(SITES, 25.033, 121.543, 2000, {"gas_station"})

    assert [item[1].name for item in found] == ["遠加油站"]


def test_sites_in_districts_matches_address() -> None:
    found = sites_in_districts(SITES, ["大安區"])

    assert [item.name for item in found] == ["遠加油站", "近寺"]


def test_category_counts_use_chinese_labels() -> None:
    assert category_counts(SITES) == {"加油站/加氣站": 1, "醫院": 1, "宗教團體": 1}


def test_query_listing_returns_counts_and_sites() -> None:
    result = service().query(listing_ids=[1], radius_m=500)

    assert result["listings"][0]["available"] is True
    assert result["listings"][0]["total"] == 1
    assert result["listings"][0]["counts"] == {"宗教團體": 1}
    assert result["listings"][0]["sites"][0]["distance_m"] == 0


def test_query_district_returns_address_matches() -> None:
    result = service().query(districts=["大安區"])

    assert result["districts"][0]["total"] == 2
    assert result["districts"][0]["counts"] == {"加油站/加氣站": 1, "宗教團體": 1}


def test_query_reports_unavailable_listing() -> None:
    result = service().query(listing_ids=[999])

    assert result["listings"] == [{"id": 999, "available": False}]
