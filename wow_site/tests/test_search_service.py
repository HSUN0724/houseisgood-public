"""搜尋與排名純函式的測試（不需資料庫）。

移植自 wow-take5 的 `tests/test_search.py`，只保留與行為契約有關的案例。
"""

from datetime import date
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from backend.models.renovation import ListingRenovation
from backend.repositories.listing_repository import like_pattern
from backend.schemas.listing import Relaxation
from backend.schemas.search import (
    AMENITIES,
    BASIC_ITEM_WEIGHTS,
    DISTRICTS,
    FURNITURE,
    PRIORITY_WEIGHTS,
    SearchPreferences,
    SearchRequest,
    district_values,
    normalize_district,
)
from backend.services import ranking_service as ranking
from backend.services import youbike_nearby
from backend.services.listing_service import image_url, is_approximate_location
from backend.services.search_service import SearchService, distance_m, nearest_places


# ---- 查詢詞彙 ----

def test_like_pattern_escapes_wildcards() -> None:
    assert like_pattern("大安") == "%大安%"
    assert like_pattern("100%") == "%100\\%%"
    assert like_pattern("a_b") == "%a\\_b%"
    assert like_pattern("back\\slash") == "%back\\\\slash%"


def test_approximate_location_flags_coarse_geocodes() -> None:
    assert is_approximate_location("street", None)
    assert is_approximate_location(None, "nominatim_lane")
    assert not is_approximate_location(None, "nominatim")


def test_district_alias_normalizes() -> None:
    assert normalize_district("南港區園區") == "南港區"
    assert SearchRequest(districts=["南港區園區"]).districts == ["南港區"]
    # 查詢時把舊寫法一起帶上，才不會漏掉來源資料的別名。
    assert set(district_values(["南港區"])) == {"南港區", "南港區園區"}


# ---- 請求驗證 ----

def test_unknown_district_rejected() -> None:
    with pytest.raises(ValidationError):
        SearchRequest(districts=["東京"])


def test_unknown_rental_type_rejected() -> None:
    with pytest.raises(ValidationError):
        SearchRequest(rental_types=[9])


def test_unknown_furniture_rejected() -> None:
    with pytest.raises(ValidationError):
        SearchRequest(furniture=[{"label": "piano", "role": "required"}])


def test_unknown_renovation_tier_rejected() -> None:
    with pytest.raises(ValidationError):
        SearchRequest(renovation_tiers=["luxury"])
    assert SearchRequest(renovation_tiers=["premium", "premium"]).renovation_tiers == ["premium"]


def test_keywords_are_deduplicated_and_trimmed() -> None:
    criterion = SearchRequest(keywords=[" 陽台 ", "陽台", ""])
    assert criterion.keywords == ["陽台"]


def test_preferences_reject_duplicate_priority() -> None:
    with pytest.raises(ValidationError):
        SearchPreferences(
            priorities=[{"key": "elevator"}, {"key": "elevator"}]
        )


def test_preferences_reject_conflicting_floors() -> None:
    with pytest.raises(ValidationError):
        SearchPreferences(priorities=[{"key": "high_floor"}, {"key": "low_floor"}])


def test_preferences_allow_eight_priorities() -> None:
    priorities = [
        {"key": "elevator"},
        {"key": "mrt_500", "threshold": 500},
        {"key": "bus_500", "threshold": 300},
        {"key": "area", "threshold": 20},
        {"key": "bathrooms", "threshold": 1},
        {"key": "bedrooms", "threshold": 2},
        {"key": "high_floor", "threshold": 3},
        {"key": "parking"},
    ]
    assert len(SearchPreferences(priorities=priorities).priorities) == 8

    with pytest.raises(ValidationError):
        SearchPreferences(
            priorities=[*priorities, {"key": "living_rooms", "threshold": 1}]
        )


def test_distance_threshold_must_be_option() -> None:
    with pytest.raises(ValidationError):
        SearchPreferences(priorities=[{"key": "mrt_500", "threshold": 123}])


# ---- 排名純函式 ----

def _feature(**overrides):
    base = {
        "bedrooms": 2,
        "bathrooms": 1,
        "living_rooms": 1,
        "area_ping": 20.0,
        "floor_type": "range",
        "current_floor_start": 3,
        "total_floor": 10,
        "floor_ratio": 0.3,
        "has_elevator": True,
        "has_parking": False,
        **{column: False for column in AMENITIES},
    }
    base.update(overrides)
    return SimpleNamespace(**base)


def test_basic_score_uses_weights() -> None:
    criterion = SearchRequest(
        amenities=[{"label": "has_tv", "role": "preferred"}],
    )
    result = ranking.basic_requirement_score(
        _feature(has_tv=True), set(), inferred=True, criterion=criterion
    )
    assert result["matched_weight"] == BASIC_ITEM_WEIGHTS["has_tv"]
    assert result["score"] == 40.0


def test_basic_score_marks_unlisted_as_unknown() -> None:
    criterion = SearchRequest(
        amenities=[{"label": "has_tv", "role": "preferred"}],
    )
    result = ranking.basic_requirement_score(
        _feature(has_tv=False), set(), inferred=True, criterion=criterion
    )
    assert result["score"] == 0.0
    assert result["coverage"] == 0.0
    assert result["items"][0]["status"] == "unknown"


def test_furniture_requires_inference() -> None:
    criterion = SearchRequest(
        furniture=[{"label": "bathtub", "role": "preferred"}],
    )
    no_inference = ranking.basic_requirement_score(
        _feature(), set(), inferred=False, criterion=criterion
    )
    detected = ranking.basic_requirement_score(
        _feature(), {"bathtub"}, inferred=True, criterion=criterion
    )
    assert no_inference["score"] == 0.0
    assert detected["score"] == 40.0


def test_priority_weights_normalize_to_sixty() -> None:
    preferences = SearchPreferences(
        priorities=[{"key": "elevator"}, {"key": "parking"}, {"key": "bedrooms"}]
    )
    result = ranking.priority_preference_score(
        _feature(bedrooms=3), preferences, medians={}
    )
    assert result["max_score"] == 60
    assert 0 <= result["score"] <= 60
    assert len(PRIORITY_WEIGHTS[3]) == 3


def test_unknown_priority_counts_as_half() -> None:
    preferences = SearchPreferences(priorities=[{"key": "parking"}])
    result = ranking.priority_preference_score(_feature(), preferences, medians={})
    assert result["items"][0]["status"] == "unknown"
    # 未知條件給 0.5 的比例分，避免直接歸零。
    assert result["score"] == 30.0


def test_quantity_priority_compares_median() -> None:
    preferences = SearchPreferences(priorities=[{"key": "bedrooms"}])
    result = ranking.priority_preference_score(
        _feature(bedrooms=3), preferences, medians={"bedrooms": 1.0}
    )
    item = result["items"][0]
    assert item["status"] == "matched"
    assert item["relative_advantage"] == 1.0


def test_area_priority_matches_selected_band() -> None:
    preferences = SearchPreferences(priorities=[{"key": "area", "threshold": 20}])

    inside = ranking.priority_preference_score(
        _feature(area_ping=25.0), preferences, medians={"area": 22.0}
    )
    item = inside["items"][0]
    assert item["status"] == "matched"
    assert item["requirement_fit"] == 1.0
    assert item["condition_score"] == 60.0
    assert "20–30 坪" in item["evidence"][0]

    outside = ranking.priority_preference_score(
        _feature(area_ping=35.0), preferences, medians={}
    )
    assert outside["items"][0]["status"] == "not_matched"
    assert outside["items"][0]["condition_score"] == 0.0


def test_area_priority_threshold_must_be_a_band() -> None:
    with pytest.raises(ValidationError):
        SearchPreferences(priorities=[{"key": "area", "threshold": 25}])


def test_rank_candidate_sums_to_final() -> None:
    criterion = SearchRequest(
        amenities=[{"label": "has_tv", "role": "preferred"}],
        furniture=[{"label": "bathtub", "role": "preferred"}],
    )
    preferences = SearchPreferences(priorities=[{"key": "elevator"}])
    rank = ranking.rank_candidate(
        _feature(has_tv=True),
        {"bathtub"},
        True,
        criterion,
        preferences,
        medians={},
    )
    assert rank["final_score"] == pytest.approx(
        rank["basic"]["raw_score"] + rank["priority"]["raw_score"], abs=0.01
    )


def test_has_hard_criteria_ignores_soft_filters() -> None:
    assert ranking.has_hard_criteria(None) is False
    assert ranking.has_hard_criteria(SearchRequest()) is False
    assert ranking.has_hard_criteria(SearchRequest(rent_max=20000)) is True
    assert (
        ranking.has_hard_criteria(
            SearchRequest(amenities=[{"label": "has_tv", "role": "required"}])
        )
        is True
    )


def test_hard_checks_flag_rent_over_budget() -> None:
    card = {"rent": 25000, "kind": 2, "district": "大安區", "rental_type": "獨立套房"}
    result = ranking.hard_checks(card, SearchRequest(rent_max=20000))
    assert result["status"] == "fail"
    assert result["checks"][0]["key"] == "rent"


def test_hard_checks_none_without_criteria() -> None:
    assert ranking.hard_checks({"rent": 1}, SearchRequest()) == {
        "status": "none",
        "checks": [],
    }


def test_radar_score_is_percentile() -> None:
    values = [10, 20, 30, 40]
    assert ranking.radar_score(values, 40, "higher") == 88
    assert ranking.radar_score(values, 10, "lower") == 88


def test_rent_burden_score_prefers_cheaper() -> None:
    cheap = ranking.rent_burden_score(10000, 20000, [10000, 20000])
    pricey = ranking.rent_burden_score(20000, 20000, [10000, 20000])
    assert cheap == 50
    assert pricey == 0


# ---- 放寬條件 ----

def test_relaxations_cover_every_hard_filter() -> None:
    service = SearchService(repository=None, listings=None)  # 只用純函式
    criterion = SearchRequest(
        rent_max=20000,
        districts=["大安區"],
        rental_types=[1],
        bedrooms=3,
        keywords=["陽台"],
        furniture=[{"label": "bathtub", "role": "required"}],
        renovation_tiers=["premium"],
    )
    kinds = [step["kind"] for step in service.relaxations(criterion)]
    assert kinds == ["rent", "district", "rooms", "furniture", "renovation", "keyword"]
    # 回應模型必須接受 relaxations() 產生的每一種 kind，否則 0 筆時 API 會 500。
    for step in service.relaxations(criterion):
        Relaxation.model_validate(step)


def test_relaxation_criteria_keep_page_out() -> None:
    service = SearchService(repository=None, listings=None)
    steps = service.relaxations(SearchRequest(rent_max=10000, page=3))
    assert "page" not in steps[0]["criteria"]


# ---- 靠近地標 ----

def test_distance_m_is_in_meters() -> None:
    # 緯度 0.001° 約 111 公尺。
    assert 100 < distance_m(25.0, 121.5, 25.001, 121.5) < 130


def test_nearest_places_picks_closest_and_drops_far_ones() -> None:
    places = [
        SimpleNamespace(name="近的", latitude=25.001, longitude=121.5),
        SimpleNamespace(name="遠的", latitude=25.010, longitude=121.5),
    ]
    listings = [
        SimpleNamespace(id=1, latitude=25.000, longitude=121.5),
        SimpleNamespace(id=2, latitude=25.009, longitude=121.5),
        SimpleNamespace(id=3, latitude=25.020, longitude=121.5),
    ]
    found = nearest_places(listings, places, 500)
    assert found[1][1] == "近的"
    assert found[2][1] == "遠的"
    # 1.1 公里，超過 500 公尺上限。
    assert 3 not in found


class _NearRepository:
    def __init__(self) -> None:
        self.rows = [
            (
                SimpleNamespace(
                    id=1,
                    rent=20000,
                    upload_date=None,
                    latitude=25.000,
                    longitude=121.5,
                    full_address="中正區某路 1 號",
                ),
                SimpleNamespace(district="中正區"),
            ),
            (
                SimpleNamespace(
                    id=2,
                    rent=10000,
                    upload_date=None,
                    latitude=25.001,
                    longitude=121.5,
                    full_address="中正區某路",
                ),
                SimpleNamespace(district="中正區"),
            ),
            (
                SimpleNamespace(
                    id=3,
                    rent=5000,
                    upload_date=None,
                    latitude=25.100,
                    longitude=121.5,
                    full_address="中正區某路 3 號",
                ),
                SimpleNamespace(district="中正區"),
            ),
        ]

    def candidate_rows(self, criterion):
        return self.rows

    # 新契約：候選以純 tuple 回傳（不水合 ORM），當頁才用 candidates_by_ids()。
    def candidate_key_rows(self, criterion, bbox=None):
        return [
            (
                listing.id,
                listing.latitude,
                listing.longitude,
                listing.rent,
                listing.upload_date,
                0,
                0.0,
            )
            for listing, _ in self.rows
        ]

    def landlord_rows(self, criterion=None):
        return []

    def candidates_by_ids(self, listing_ids):
        wanted = set(listing_ids)
        return [
            (listing, feature)
            for listing, feature in self.rows
            if listing.id in wanted
        ]

    def counts(self, ids, labels):
        return {}

    def transit_map(self, ids):
        return {}

    def inferred_ids(self, ids):
        return set()

    def renovation_map(self, ids):
        return {}


class _Places:
    def matching(self, keyword):
        return [SimpleNamespace(name="麥當勞", latitude=25.0015, longitude=121.5)]


def test_search_filters_and_orders_by_near_place() -> None:
    service = SearchService(
        repository=_NearRepository(), listings=_CardListings(), places=_Places()
    )
    result = service.search(SearchRequest(near_place="麥當勞"))
    assert result["total"] == 2
    # 最近的排前面，而不是租金或偏好分數。
    assert [item["id"] for item in result["items"]] == [2, 1]
    assert result["items"][0]["near_place_name"] == "麥當勞"
    assert result["items"][0]["near_place_distance_m"] < result["items"][1][
        "near_place_distance_m"
    ]
    # 地址沒有門牌 → 標成推估距離。
    assert result["items"][0]["near_place_approximate"] is True
    assert result["items"][1]["near_place_approximate"] is False
    assert result["near_place"] == {
        "query": "麥當勞",
        "available": True,
        "place_count": 1,
        "matched": 2,
        "max_distance_m": 500,
    }


class _MultiPlaces:
    def __init__(self) -> None:
        self.places = {
            "消防局": [
                SimpleNamespace(name="消防局", latitude=25.0015, longitude=121.5)
            ],
            "麥當勞": [
                SimpleNamespace(name="麥當勞", latitude=25.0005, longitude=121.5)
            ],
        }

    def matching(self, keyword):
        return self.places.get(keyword, [])


def test_search_requires_all_near_places_by_default() -> None:
    service = SearchService(
        repository=_NearRepository(), listings=_CardListings(), places=_MultiPlaces()
    )
    result = service.search(
        SearchRequest(
            near_places=["消防局", "麥當勞"],
            near_distance_m=100,
            near_match="all",
        )
    )

    # 只有 id=2 同時在消防局與麥當勞 100 公尺內。
    assert [item["id"] for item in result["items"]] == [2]
    assert [item["name"] for item in result["items"][0]["near_places"]] == [
        "消防局",
        "麥當勞",
    ]
    assert [item["matched"] for item in result["near_places"]] == [1, 2]
    assert result["near_match"] == "all"
    assert result["near_place"]["query"] == "消防局"


def test_search_accepts_any_near_place() -> None:
    service = SearchService(
        repository=_NearRepository(), listings=_CardListings(), places=_MultiPlaces()
    )
    result = service.search(
        SearchRequest(
            near_places=["消防局", "麥當勞"],
            near_distance_m=100,
            near_match="any",
        )
    )

    assert {item["id"] for item in result["items"]} == {1, 2}
    first = next(item for item in result["items"] if item["id"] == 1)
    assert [item["name"] for item in first["near_places"]] == ["麥當勞"]


def test_search_ignores_unavailable_near_place_for_any() -> None:
    class PartialPlaces:
        def matching(self, keyword):
            if keyword == "消防局":
                return [
                    SimpleNamespace(name="消防局", latitude=25.0015, longitude=121.5)
                ]
            return []

    service = SearchService(
        repository=_NearRepository(), listings=_CardListings(), places=PartialPlaces()
    )
    result = service.search(
        SearchRequest(near_places=["消防局", "不存在的地標"], near_match="any")
    )

    assert result["total"] == 2
    assert result["near_places"][1]["available"] is False


def test_search_supports_youbike_station(monkeypatch) -> None:
    monkeypatch.setattr(
        youbike_nearby,
        "places",
        lambda: [
            youbike_nearby.YouBikePlace(
                id="youbike-1",
                name="捷運大安站",
                brand=None,
                label="YouBike",
                kind="youbike",
                latitude=25.0015,
                longitude=121.5,
            )
        ],
    )
    service = SearchService(
        repository=_NearRepository(), listings=_CardListings(), places=_MultiPlaces()
    )
    result = service.search(
        SearchRequest(
            near_places=["YouBike", "麥當勞"],
            near_distance_m=100,
            near_match="all",
        )
    )

    # 只有 id=2 同時在 YouBike 與麥當勞 100 公尺內。
    assert [item["id"] for item in result["items"]] == [2]
    assert [item["name"] for item in result["items"][0]["near_places"]] == [
        "捷運大安站",
        "麥當勞",
    ]
    assert result["near_places"][0]["query"] == "YouBike"
    assert result["near_places"][0]["error"] is None


def test_search_reports_youbike_source_error(monkeypatch) -> None:
    def fail():
        raise RuntimeError("down")

    monkeypatch.setattr(youbike_nearby, "places", fail)
    service = SearchService(
        repository=_NearRepository(), listings=_CardListings(), places=_MultiPlaces()
    )
    result = service.search(SearchRequest(near_places=["YouBike"]))

    assert result["total"] == 0
    assert result["near_places"][0]["available"] is False
    assert result["near_places"][0]["error"] == "YouBike 資料暫時無法取得"
    assert result["relaxations"] == []


def test_search_reports_unknown_near_place_without_relaxations() -> None:
    class NoPlaces:
        def matching(self, keyword):
            return []

    service = SearchService(
        repository=_NearRepository(), listings=_CardListings(), places=NoPlaces()
    )
    result = service.search(SearchRequest(near_place="不存在的地標"))
    assert result["total"] == 0
    assert result["relaxations"] == []
    assert result["near_place"]["available"] is False


def test_relaxation_widens_distance_for_near_place() -> None:
    service = SearchService(repository=None, listings=None)
    steps = service.relaxations(SearchRequest(near_place="麥當勞"))
    assert steps[0]["kind"] == "place"
    assert steps[0]["criteria"]["near_distance_m"] == 1000
    Relaxation.model_validate(steps[0])


def test_relaxation_widens_distance_for_multiple_near_places() -> None:
    service = SearchService(repository=None, listings=None)
    steps = service.relaxations(
        SearchRequest(near_places=["消防局", "麥當勞"])
    )
    assert steps[0]["kind"] == "place"
    assert steps[0]["criteria"]["near_distance_m"] == 1000
    assert steps[0]["criteria"]["near_places"] == ["消防局", "麥當勞"]
    Relaxation.model_validate(steps[0])



# ---- 裝潢等級排序 ----

class _RenovationRepository:
    """search() 只會用到的查詢；三間都被判為高階，但把握程度不同。"""

    def __init__(self) -> None:
        self.rows = [
            (SimpleNamespace(id=1, rent=10000, upload_date=None), None),
            (SimpleNamespace(id=2, rent=20000, upload_date=None), None),
            (SimpleNamespace(id=3, rent=30000, upload_date=None), None),
        ]
        self.renovation = {
            1: ListingRenovation(listing_id=1, tier="premium", p_basic=0.1, p_standard=0.4, p_premium=0.5),
            2: ListingRenovation(listing_id=2, tier="premium", p_basic=0.0, p_standard=0.1, p_premium=0.9),
            3: ListingRenovation(listing_id=3, tier="standard", p_basic=0.1, p_standard=0.6, p_premium=0.3),
        }

    def candidate_rows(self, criterion):
        return self.rows

    def landlord_rows(self, criterion=None):
        return []

    def page_candidate_keys(self, criterion, *, limit):
        # 新契約：排序（含裝潢機率）在 SQL 完成，這裡照同樣的鍵模擬。
        def renovation(listing_id):
            row = self.renovation.get(listing_id)
            if row is None or not criterion.renovation_tiers:
                return 0.0
            return max(row.probability(tier) for tier in criterion.renovation_tiers)

        ordered = sorted(
            self.rows,
            key=lambda row: (
                -renovation(row[0].id),
                row[0].rent or 500000,
                -((row[0].upload_date or date.min).toordinal()),
                row[0].id,
            ),
        )
        return [
            (row.id, row.rent, row.upload_date, 0, renovation(row.id))
            for row, _ in ordered[:limit]
        ], len(self.rows)

    def candidates_by_ids(self, listing_ids):
        wanted = set(listing_ids)
        return [row for row in self.rows if row[0].id in wanted]

    def candidate_count(self, criterion, *, only_ids=None):
        return 0 if only_ids else len(self.rows)

    def counts(self, ids, labels):
        return {}

    def transit_map(self, ids):
        return {}

    def inferred_ids(self, ids):
        return set()

    def renovation_map(self, ids):
        return {i: self.renovation[i] for i in ids if i in self.renovation}


class _CardListings:
    @staticmethod
    def preferred_match(criterion, present, feature):
        return [], 0

    @staticmethod
    def card(listing, feature, present, criterion, transit=None, renovation=None):
        return {"id": listing.id, "renovation": renovation.tier if renovation else None}


def test_search_orders_by_selected_tier_probability() -> None:
    service = SearchService(repository=_RenovationRepository(), listings=_CardListings())
    result = service.search(SearchRequest(renovation_tiers=["premium"]))
    # 高階機率 0.9 > 0.5 > 0.3；沒勾等級時原本會依租金由低到高（1, 2, 3）。
    assert [item["id"] for item in result["items"]] == [2, 1, 3]
    # 勾多個等級時，取所選等級中最高的機率。
    result = service.search(SearchRequest(renovation_tiers=["standard", "premium"]))
    assert [item["id"] for item in result["items"]] == [2, 3, 1]


def test_search_without_tiers_keeps_rent_order_and_shows_tier() -> None:
    service = SearchService(repository=_RenovationRepository(), listings=_CardListings())
    result = service.search(SearchRequest())
    assert [item["id"] for item in result["items"]] == [1, 2, 3]
    assert [item["renovation"] for item in result["items"]] == ["premium", "premium", "standard"]


# ---- 圖片網址 ----

def test_image_url_uses_bucket_and_zero_padded_position() -> None:
    url = image_url(22035353, 1)
    assert url is not None
    assert url.endswith("/rental-images/591/22035353/22035353_001.jpg")


def test_image_url_none_without_source_id() -> None:
    assert image_url(None, 1) is None


def test_meta_vocabulary_is_complete() -> None:
    assert len(DISTRICTS) == 41
    assert set(FURNITURE).isdisjoint(AMENITIES)


# ---- 地標外框 ----

def test_near_bbox_covers_every_place_with_margin() -> None:
    from backend.services.search_service import SearchService

    sources = [
        {
            "source": [
                SimpleNamespace(latitude=25.02, longitude=121.53),
                SimpleNamespace(latitude=25.05, longitude=121.56),
            ]
        }
    ]
    south, north, west, east = SearchService._near_bbox(sources, 500)

    assert south < 25.02 and north > 25.05
    assert west < 121.53 and east > 121.56
    # 外擴至少是「500 公尺 ÷ 每度 111,320 公尺」。
    assert north - 25.05 >= 500 / 111320


def test_near_bbox_is_none_without_places() -> None:
    from backend.services.search_service import SearchService

    assert SearchService._near_bbox([{"source": []}], 500) is None
