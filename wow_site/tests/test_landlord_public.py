"""房東公開搜尋／詳情：只有 ORM 記憶體物件與 SQL、儲存替身。"""

from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.engine import Engine

from backend.models.house import House, HouseFeature, HouseFacility, HouseImage, LandlordListing
from backend.persistence.storage.seaweedfs import SeaweedFSStorage
from backend.landlord.evidence import landlord_inference
from backend.repositories.detection_repository import DetectionRepository
from backend.repositories.landlord_repository import LandlordRepository
from backend.repositories.listing_repository import (
    RANK_FEATURE_FIELDS,
    ListingRepository,
    RankFeature,
    RankKey,
)
from backend.schemas.listing import ListingDetail, SearchResponse, RankedSearchResponse
from backend.schemas.search import SearchRequest, SearchPreferences
from backend.services.listing_service import ListingService
from backend.services.search_service import SearchService


@pytest.fixture(autouse=True)
def no_external_services(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("公開查詢測試不得連線 PostgreSQL 或操作圖片")
    monkeypatch.setattr(Engine, "connect", forbidden)
    for name in ["get", "put", "delete"]:
        monkeypatch.setattr(SeaweedFSStorage, name, forbidden)


def landlord(house_id=100, rent=15000, confirmed=None):
    house = House(id=house_id, source="landlord", source_listing_id=house_id,
                  is_active=False, title="房東測試房源", rent=rent, kind=2,
                  upload_date=date(2026, 11, 2), description="房東自填描述", full_address="台北市大安區測試路",
                  rental_period="最短租期12個月")
    house.feature = HouseFeature(house_id=house_id, district="大安區", area_ping=8,
        bedrooms=1, bathrooms=1, living_rooms=0, current_floor_start=3, total_floor=5,
        layout_type="suite", cooking_allowed=True, has_refrigerator=True)
    house.images = [HouseImage(house_id=house_id, media_type="photo", sort_order=0,
                               storage_key=f"landlord/{house_id}/cover.png", url="unused")]
    house.facilities = [HouseFacility(house_id=house_id, source="listing", sort_order=0, tag="冰箱"),
                        HouseFacility(house_id=house_id, source="vision", sort_order=0, tag="浴缸")]
    return LandlordListing(house_id=house_id, house=house, status="unpublished", analysis_status="pending",
        deposit=30000, management_fee=500, confirmed_facilities=confirmed)


def repository(row, source_rows=()):
    session = MagicMock()
    session.execute.return_value.all.return_value = list(source_rows)
    session.execute.return_value.first.return_value = None
    session.execute.return_value.__iter__.side_effect = lambda: iter([])
    session.scalars.return_value.all.side_effect = lambda: (
        [row] if row.house.source == "landlord" and row.house.is_active and row.status == "published" else [])
    repo = ListingRepository(session)
    return repo


def test_public_query_requires_both_flags_and_only_reads():
    row = landlord()
    repo = repository(row)
    assert repo.landlord_rows(SearchRequest()) == []
    stmt = repo.session.scalars.call_args.args[0]
    sql = str(stmt.compile(dialect=postgresql.dialect()))
    assert "wow.house.is_active IS true" in sql
    assert "wow.landlord_listing.status =" in sql
    assert stmt.compile().params["status_1"] == "published"
    assert stmt.compile().params["source_1"] == "landlord"
    assert repo.landlord_rows(listing_ids=[]) == []
    row.status = "published"  # 舊版已上架但旗標仍 false 不能公開。
    assert repo.landlord_rows(SearchRequest()) == []
    LandlordRepository(Mock()).publish_landlord_listing(row)
    assert [listing.id for listing, _ in repo.candidate_rows(SearchRequest())] == [100]
    LandlordRepository(Mock()).withdraw_landlord_listing(row)
    assert repo.candidate_rows(SearchRequest()) == []
    assert ListingService(repo).detail(100) is None
    repo.session.commit.assert_not_called()
    repo.session.add.assert_not_called()


def test_filters_use_wow_columns_and_confirmed_equipment():
    repo = repository(landlord())
    criteria = SearchRequest(districts=["大安區"], rental_types=[2], rent_min=10000, rent_max=18000,
        area_min=6, area_max=12, bedrooms=1,
        amenities=[{"label": "has_refrigerator", "role": "required"}],
        furniture=[{"label": "bathtub", "role": "required"}], keywords=["測試"])
    repo.landlord_rows(criteria)
    stmt = repo.session.scalars.call_args.args[0]
    sql = str(stmt.compile(dialect=postgresql.dialect()))
    for fragment in ["wow.house.rent >=", "wow.house.rent <=", "wow.house.kind IN", "wow.house_feature.district IN",
                     "wow.house_feature.area_ping >=", "wow.house_feature.area_ping <=", "wow.house_feature.bedrooms >=",
                     "wow.house.title ILIKE", "confirmed_facilities @>", "wow.house_facility"]:
        assert fragment in sql
    assert "lateterm." not in sql and "app.listing_inference" not in sql
    assert "jsonb_typeof(wow.landlord_listing.confirmed_facilities)" in sql
    assert "suite" in stmt.compile().params.values()
    repo.landlord_rows(SearchRequest(renovation_tiers=["premium"]))
    assert "WHERE false" in str(repo.session.scalars.call_args.args[0].compile(dialect=postgresql.dialect()))


def test_updated_time_search_uses_landlord_updated_at_and_excludes_591():
    row = landlord()
    LandlordRepository(Mock()).publish_landlord_listing(row)
    row.updated_at = datetime(2026, 11, 3, 2, tzinfo=timezone.utc)
    repo = repository(row, [("591 listing", "591 feature")])
    criterion = SearchRequest(
        updated_after="2026-11-01T00:00:00+08:00",
        updated_before="2026-11-04T00:00:00+08:00",
        sort_by="updated_at_desc",
    )

    rows = repo.candidate_rows(criterion)

    assert [listing.id for listing, _ in rows] == [100]
    repo.session.execute.assert_not_called()
    stmt = repo.session.scalars.call_args.args[0]
    sql = str(stmt.compile(dialect=postgresql.dialect()))
    assert "wow.landlord_listing.updated_at >=" in sql
    assert "wow.landlord_listing.updated_at <=" in sql


def test_updated_time_search_sorts_newest_first_and_returns_timestamp():
    newer = landlord(house_id=100, rent=20000)
    LandlordRepository(Mock()).publish_landlord_listing(newer)
    newer.updated_at = datetime(2026, 11, 3, 2, tzinfo=timezone.utc)
    older = landlord(house_id=101, rent=10000)
    LandlordRepository(Mock()).publish_landlord_listing(older)
    older.updated_at = datetime(2026, 11, 2, 2, tzinfo=timezone.utc)
    repo = repository(newer)
    repo.session.scalars.return_value.all.side_effect = lambda: [older, newer]
    repo.counts = Mock(return_value={})
    repo.transit_map = Mock(return_value={})
    repo.inferred_ids = Mock(return_value=set())
    repo.renovation_map = Mock(return_value={})

    result = SearchService(repo, ListingService(repo)).search(
        SearchRequest(sort_by="updated_at_desc")
    )

    assert [item["id"] for item in result["items"]] == [100, 101]
    assert result["items"][0]["updated_at"] == "2026-11-03T02:00:00+00:00"


@pytest.mark.parametrize("confirmed", [None, [], ["冷氣", "窗戶"]])
def test_landlord_detail_uses_storage_keys_and_separates_confirmation_from_vision(confirmed):
    row = landlord(confirmed=confirmed)
    LandlordRepository(Mock()).publish_landlord_listing(row)
    repo = repository(row)
    result = ListingService(repo).detail(100)
    ListingDetail.model_validate(result)
    assert result["source"] == "landlord" and result["confirmed_facilities"] == confirmed
    assert result["equipment_facilities"] == (sorted(confirmed) if confirmed is not None else ["冰箱", "浴缸"])
    assert result["images"][0]["url"].endswith("/landlord/100/cover.png")
    assert "/591/" not in result["image_url"]
    assert result["deposit"] == "30,000 元" and result["management_fee"] == "500 元／月"
    assert result["radar"] is None and result["inference"] is None
    assert result["furniture_evidence"] == {} and result["inferred"] is False
    assert "contact_phone" not in result and "owner_user_id" not in result
    assert row.house.feature.has_refrigerator is True  # 讀取不改寫刊登旗標或原始證據。
    assert [f.tag for f in row.house.facilities] == ["冰箱", "浴缸"]
    # 只讀取 591 的比較樣本，不將同 ID 的 591 詳情當作房東資料。
    assert all("lateterm.ml_listing_features" in str(call.args[0]) for call in repo.session.execute.call_args_list)


def test_mixed_search_deduplicates_then_sorts_and_paginates_globally():
    row = landlord(rent=20000)
    LandlordRepository(Mock()).publish_landlord_listing(row)
    older = landlord(house_id=1, rent=10000)
    source, feature = ListingRepository._landlord_row(older)
    del source.image_urls, source.landlord_record  # 模擬原有 591 資料格式。
    del feature.landlord_equipment_source
    source.fk_source_listing_id = 9001
    repo = repository(row, [(source, feature), (source, feature)])
    repo.counts = Mock(return_value={})
    repo.transit_map = Mock(return_value={})
    repo.inferred_ids = Mock(return_value=set())
    repo.renovation_map = Mock(return_value={})
    repo.candidate_count = Mock(
        side_effect=lambda criterion, only_ids=None: 0 if only_ids else 1
    )
    repo.page_candidate_keys = Mock(
        return_value=([(source.id, source.rent, source.upload_date, 0, 0.0)], 1)
    )
    # 沒有關鍵字時 `ranked()` 走 SQL 評分＋分頁：替身照新契約回傳
    # `(當頁 [(id, rent, 分數, priority)], 總數, unknown_total, 中位數)`。
    repo.rank_page_keys = Mock(return_value=([(source.id, source.rent, 0.0)], 1))
    repo.rank_scored_page = Mock(
        return_value=([(source.id, source.rent, 0.0, 0.0)], 1, 0)
    )
    repo.candidates_by_ids = Mock(return_value=[(source, feature)])
    # `ranked()` 改用輕量欄位（rank_rows）取得候選；替身照新契約回傳。
    repo.rank_rows = Mock(
        return_value=[
            RankKey(
                source.id,
                source.rent,
                RankFeature(
                    *[getattr(feature, name, None) for name in RANK_FEATURE_FIELDS]
                ),
                False,
                None,
                None,
                None,
                None,
                False,
                frozenset(),
            )
        ]
    )
    service = SearchService(repo, ListingService(repo))
    first = service.search(SearchRequest(page_size=1))
    second = service.search(SearchRequest(page_size=1, page=2))
    assert first["total"] == second["total"] == 2
    assert first["items"][0]["id"] == 1 and second["items"][0]["id"] == 100
    assert first["items"][0]["image_url"].endswith("591/9001/9001_001.jpg")
    assert second["items"][0]["image_url"].endswith("landlord/100/cover.png")
    assert service.search(SearchRequest(page_size=1, page=3))["items"] == []
    SearchResponse.model_validate(first)
    ranked = service.ranked(SearchRequest(page_size=1), SearchPreferences(priorities=[]))
    assert ranked["total"] == ranked["rank_meta"]["candidate_total"] == 2
    assert ranked["items"][0]["id"] == 1
    RankedSearchResponse.model_validate(ranked)


def test_591_filters_and_detail_fallback_are_retained():
    repo = repository(landlord())
    repo.session.execute.return_value.first.return_value = None
    assert ListingService(repo).detail(999) is None
    assert "lateterm.listing" in str(repo.session.execute.call_args.args[0])
    repo.candidate_rows(SearchRequest(districts=["大安區"], furniture=[{"label": "bathtub", "role": "required"}]))
    sql = str(repo.session.execute.call_args.args[0].compile(dialect=postgresql.dialect()))
    assert "lateterm.source_listings.is_active IS true" in sql
    assert "lateterm.ml_listing_features.district IN" in sql
    assert "app.listing_inference" in sql


def test_confirmed_furniture_is_not_described_as_yolo_evidence():
    from backend.services.ranking_service import basic_item_status
    row = landlord(confirmed=["浴缸"])
    LandlordRepository(Mock()).publish_landlord_listing(row)
    repo = repository(row)
    present = repo.counts([100], ("bathtub",))[100]
    assert present == {"bathtub"}
    _, feature = repo._landlord_row(row)
    status, evidence = basic_item_status("bathtub", feature, present, False)
    assert status == "matched" and "房東" in evidence and "照片偵測到" not in evidence


def test_existing_591_detail_keeps_source_images_and_inference_contract():
    listing, feature = ListingRepository._landlord_row(landlord())
    del listing.image_urls, listing.landlord_record
    del feature.landlord_equipment_source
    listing.fk_source_listing_id = 9001
    repo = Mock(spec=ListingRepository)
    repo.landlord_rows.return_value = []
    repo.detail_row.return_value = (listing, feature, True)
    repo.furniture_evidence.return_value = (set(), {})
    repo.inference_for.return_value = None
    repo.transit_map.return_value = {}
    repo.renovation_map.return_value = {}
    repo.radar_rows.return_value = []
    detail = ListingService(repo).detail(100)
    ListingDetail.model_validate(detail)
    assert detail["source"] == "591"
    assert detail["images"][0]["url"].endswith("591/9001/9001_001.jpg")
    assert detail["confirmed_facilities"] is None
    assert detail["inference"] is None and detail["delisted"] is False


def detection(row, run="run-1", *, key=None, status="done", items=None):
    return SimpleNamespace(run_id=run, storage_key=key or row.house.images[0].storage_key,
        status=status, sort_order=99, updated_at=None,
        detections=items if items is not None else [
            {"label": "refrigerator", "conf": .8}, {"label": "refrigerator", "conf": .9},
            {"label": "wardrobe", "conf": .7}, {"label": "bathtub", "conf": .3}])


def test_public_landlord_reads_raw_vision_separately_from_confirmation(monkeypatch):
    row = landlord(confirmed=["浴缸"])
    row.analysis_status, row.analysis_run_id = "done", "run-1"
    LandlordRepository(Mock()).publish_landlord_listing(row)
    read = Mock(return_value=[(detection(row), {"wardrobe": .6})])
    monkeypatch.setattr(DetectionRepository, "landlord_detection_rows", read)
    repo = repository(row)
    result = ListingService(repo, DetectionRepository(repo.session)).detail(100)
    ListingDetail.model_validate(result)
    assert result["inferred"] is True and result["analysis_status"] == "done"
    assert result["inference"]["model"] == "yolo26m"
    assert result["inference"]["image_count"] == 1
    assert result["furniture_evidence"] == {
        "冰箱": [{"position": 1, "confidence": .9}],
        "衣櫃": [{"position": 1, "confidence": .7}],
    }
    assert result["confirmed_facilities"] == result["equipment_facilities"] == ["浴缸"]
    assert "浴缸" not in result["furniture_present"]
    assert row.confirmed_facilities == ["浴缸"]


@pytest.mark.parametrize("status,run,records,expected", [
    ("done", None, ["one"], True),  # 舊房源唯一完整批次
    ("done", None, ["one", "two"], False),
    ("done", "new", ["old"], False),
    ("done", "new", [], False),
    ("pending", "one", ["one"], False),
    ("failed", "one", ["one"], False),
])
def test_landlord_vision_requires_current_complete_run(monkeypatch, status, run, records, expected):
    row = landlord()
    row.analysis_status, row.analysis_run_id = status, run
    records = [(detection(row, rid), None) for rid in records]
    evidence, inference, _ = landlord_inference(row, records)
    assert (inference is not None) is expected
    assert bool(evidence) is expected


def test_landlord_vision_uses_current_photo_positions_and_rejects_incomplete_results(monkeypatch):
    row = landlord()
    row.analysis_status, row.analysis_run_id = "done", "run-1"
    row.house.images.append(HouseImage(house_id=100, media_type="photo", sort_order=7,
                                     storage_key="landlord/100/new.jpg", url="unused"))
    first, second = detection(row), detection(row, key="landlord/100/new.jpg")
    assert landlord_inference(row, [(first, None)]) == ({}, None, "unconfirmed")
    records = [(first, None), (second, None)]
    row.house.images[0].sort_order = 9  # 換封面不使用辨識當時的位置。
    evidence, info, _ = landlord_inference(row, records)
    assert [entry["position"] for entry in evidence["冰箱"]] == [1, 2]
    assert info["image_count"] == 2
    second.status = "failed"
    assert landlord_inference(row, records) == ({}, None, "unconfirmed")


@pytest.mark.parametrize("status,expected", [("pending", False), ("failed", False), ("done", True)])
def test_search_and_ranked_cards_map_landlord_analysis_status(status, expected):
    row = landlord()
    row.analysis_status = status
    LandlordRepository(Mock()).publish_landlord_listing(row)
    repo = repository(row)
    for name, value in [("counts", {}), ("transit_map", {}), ("inferred_ids", set()), ("renovation_map", {})]:
        setattr(repo, name, Mock(return_value=value))
    service = SearchService(repo, ListingService(repo))
    for result in [service.search(SearchRequest()), service.ranked(SearchRequest(), SearchPreferences(priorities=[]))]:
        card = result["items"][0]
        assert card["inferred"] is expected
        assert card["analysis_status"] == status and card["source"] == "landlord"


def test_public_review_status_matches_landlord_saved_snapshot(monkeypatch):
    from backend.landlord.evidence import equipment_evidence_snapshot
    row = landlord(confirmed=[])
    row.analysis_status, row.analysis_run_id = "done", "run-1"
    records = [(detection(row), None)]
    row.confirmation_snapshot = equipment_evidence_snapshot(row, "run-1", records)
    assert landlord_inference(row, records)[2] == "confirmed"  # 空清單仍是有效確認。
    row.house.images[0].sort_order = 8
    assert landlord_inference(row, records)[2] == "confirmed"  # 換封面不過期。
    row.house.images.append(HouseImage(house_id=100, media_type="photo", sort_order=9,
                                     storage_key="landlord/100/new.jpg", url="unused"))
    assert landlord_inference(row, records)[2] == "stale"
    row.house.images.pop()
    row.house.facilities[0].tag = "冷氣"
    assert landlord_inference(row, records)[2] == "stale"
    assert row.confirmed_facilities == []


@pytest.mark.parametrize("count", [29, 30])
def test_landlord_radar_uses_existing_cohort_threshold_and_listing_flags(count):
    row = landlord(confirmed=["冷氣", "床", "浴缸"])
    LandlordRepository(Mock()).publish_landlord_listing(row)
    repo = repository(row)
    repo.radar_rows = Mock(return_value=[(i, 18000 + i, 10, True) for i in range(count)])
    repo.transit_map = Mock(return_value={})
    result = ListingService(repo).detail(100)
    if count < 30:
        assert result["radar"] is None
    else:
        radar = result["radar"]
        assert radar["cohort"] == {"label": "大安區・獨立套房", "sample_size": 30, "fallback": False}
        assert next(axis for axis in radar["axes"] if axis["key"] == "amenities")["value"] == 2  # 原有計數包含冰箱及可開伙。
        assert next(axis for axis in radar["axes"] if axis["key"] == "mrt")["score"] is None
        assert sum(axis["score"] is not None for axis in radar["axes"]) == 4
    assert repo.radar_rows.call_args.args[:2] == (100, 2)
    assert row.house.feature.has_refrigerator is True


def test_landlord_analysis_and_main_near_place_search_work_together():
    from types import SimpleNamespace
    row = landlord()
    row.analysis_status = "done"
    row.house.latitude, row.house.longitude = 25.001, 121.5
    LandlordRepository(Mock()).publish_landlord_listing(row)
    repo = repository(row)
    for name, value in [("counts", {}), ("transit_map", {}), ("inferred_ids", set()), ("renovation_map", {})]:
        setattr(repo, name, Mock(return_value=value))
    places = Mock()
    places.matching.return_value = [SimpleNamespace(name="測試超商", latitude=25.0015, longitude=121.5)]
    result = SearchService(repo, ListingService(repo), places=places).search(SearchRequest(near_place="超商"))
    card = result["items"][0]
    assert result["total"] == 1
    assert card["source"] == "landlord" and card["inferred"] is True
    assert card["analysis_status"] == "done" and card["near_place_name"] == "測試超商"
    assert 0 < card["near_place_distance_m"] < 500
    SearchResponse.model_validate(result)


@pytest.mark.parametrize("consent", [False, True])
def test_only_explicitly_public_landlord_contact_is_returned(consent):
    from backend.models.house import HouseText
    from backend.schemas.landlord import LandlordTerms
    row = landlord()
    row.contact_name, row.contact_phone = "測試房東", "0912345678"
    row.contact_role, row.contact_hours = "agent", ""
    row.house.texts = [HouseText(category="landlord_terms", sort_order=0,
        line_text=LandlordTerms(publish_contact=consent, rent_includes=["水費", "管理費"], electricity_fee_method="台電繳費").model_dump_json())]
    LandlordRepository(Mock()).publish_landlord_listing(row)
    repo = repository(row)
    result = ListingService(repo).detail(row.house_id)
    assert result["water_fee"] == "租金已含水費" and result["management_fee"] == "租金已含管理費"
    assert result["rent_includes"] == "水費、管理費"
    assert result["electricity_fee"] == "台電繳費"
    if consent:
        assert result["landlord_contact"] == {"name": "測試房東", "phone": "0912345678", "role": "agent", "hours": None}
    else: assert result["landlord_contact"] is None
    LandlordRepository(Mock()).withdraw_landlord_listing(row)
    assert ListingService(repo).detail(row.house_id) is None


def test_landlord_favorite_api_uses_existing_storage_and_hides_withdrawn(monkeypatch):
    from fastapi.testclient import TestClient
    from backend.main import app
    from backend.deps import get_favorite_service
    from backend.routers.auth import get_current_user
    from backend.services.favorite_service import FavoriteService
    from tests.fakes import FakeFavoriteRepository
    row = landlord()
    repo = repository(row)
    for name, value in [("counts", {}), ("transit_map", {}), ("inferred_ids", set()), ("renovation_map", {})]:
        setattr(repo, name, Mock(return_value=value))
    favorites = FakeFavoriteRepository()
    app.dependency_overrides[get_favorite_service] = lambda: FavoriteService(favorites, repo, ListingService(repo))
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(user_id=7)
    headers = {"Origin": "http://localhost:3000"}
    path = f"/api/favorites/{row.house_id}"
    try:
        with TestClient(app) as client:
            assert client.put(path, headers=headers).status_code == 404
            LandlordRepository(Mock()).publish_landlord_listing(row)
            assert client.put(path, headers=headers).status_code == 200
            assert client.put(path, headers=headers).status_code == 200
            result = client.get("/api/favorites")
            assert result.status_code == 200, result.text
            assert [item["id"] for item in result.json()["items"]] == [row.house_id]
            assert result.json()["items"][0]["source"] == "landlord"
            assert favorites.listing_ids(7) == [row.house_id]
            LandlordRepository(Mock()).withdraw_landlord_listing(row)
            assert client.get("/api/favorites").json()["items"] == []
            assert client.put(path, headers=headers).status_code == 404
            assert client.delete(path, headers=headers).status_code == 200
            assert favorites.listing_ids(7) == []
            assert client.delete(path, headers=headers).status_code == 200
    finally:
        app.dependency_overrides.clear()
