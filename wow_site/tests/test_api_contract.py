"""API 契約測試：確認回應欄位與 response_model 完全一致。

用假的 service 覆寫依賴，因此不需要資料庫；欄位名稱若有增刪而模型沒跟上，
這裡會直接失敗（FastAPI 會把模型沒宣告的欄位濾掉，造成前端缺資料）。
"""

from __future__ import annotations

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.deps import (
    get_assistant_service,
    get_favorite_service,
    get_listing_service,
    get_search_service,
)
from backend.main import app
from backend.routers.auth import get_current_user
from backend.schemas.search import SearchRequest
from backend.schemas.listing import (
    Card,
    CompareResponse,
    FavoriteList,
    ListingDetail,
    MapMarker,
    MapSearchResponse,
    PersonalCompareResponse,
    RankedSearchResponse,
    RentMedianResponse,
    SearchResponse,
)
from tests.fakes import (
    FakeAssistantService,
    FakeFavoriteService,
    FakeListingService,
    FakeSearchService,
    FakeUser,
)

client = TestClient(app)

# 會改狀態的端點有 CSRF origin 檢查；測試一律帶合法的 Origin。
ORIGIN = {"Origin": "http://localhost:3000"}


@pytest.fixture(autouse=True)
def _overrides():
    app.dependency_overrides[get_search_service] = lambda: FakeSearchService()
    app.dependency_overrides[get_listing_service] = lambda: FakeListingService()
    app.dependency_overrides[get_favorite_service] = lambda: FakeFavoriteService()
    app.dependency_overrides[get_assistant_service] = lambda: FakeAssistantService()
    app.dependency_overrides[get_current_user] = lambda: FakeUser(1)
    yield
    app.dependency_overrides.clear()


def _keys(model) -> set[str]:
    return set(model.model_fields)


def test_search_contract() -> None:
    body = client.post("/api/search", json={"page": 1}).json()
    assert set(body) == _keys(SearchResponse)
    assert set(body["items"][0]) == _keys(Card)


def test_ranked_search_contract() -> None:
    body = client.post(
        "/api/search/rank",
        json={"criteria": {}, "preferences": {"version": 1, "priorities": []}},
    ).json()
    assert set(body) == _keys(RankedSearchResponse)
    item = body["items"][0]
    assert "rank" in item
    assert set(item["rank"]) == {
        "final_score",
        "basic_score",
        "priority_score",
        "basic",
        "priority",
        "unknown",
        "coverage",
        "reliable",
    }


def test_rent_median_contract() -> None:
    body = client.post("/api/search/rent-median", json={}).json()
    assert set(body) == _keys(RentMedianResponse)


def test_map_search_contract() -> None:
    body = client.post(
        "/api/search/map",
        json={"bounds": {"north": 25.1, "south": 25.0, "east": 121.6, "west": 121.5}},
    ).json()
    assert set(body) == _keys(MapSearchResponse)
    assert set(body["markers"][0]) == _keys(MapMarker)
    assert body["truncated"] is True


def test_map_bounds_must_be_ordered() -> None:
    response = client.post(
        "/api/search/map",
        json={"bounds": {"north": 25.0, "south": 25.1, "east": 121.6, "west": 121.5}},
    )
    assert response.status_code == 422


def test_listing_detail_contract() -> None:
    body = client.get("/api/listings/7").json()
    assert set(body) == _keys(ListingDetail)
    assert set(body["images"][0]) == {"position", "url"}
    assert set(body["mrt_station"]) == {"station_key", "name", "distance_m"}
    assert set(body["bus_stop"]) == {"stop_uid", "name", "distance_m"}


def test_compare_contract() -> None:
    body = client.post("/api/compare", json={"listing_ids": [1, 2]}).json()
    assert set(body) == _keys(CompareResponse)
    assert set(body["items"][0]) == _keys(Card)


def test_personal_compare_contract() -> None:
    body = client.post(
        "/api/compare/personal", json={"listing_ids": [1, 2]}
    ).json()
    assert set(body) == _keys(PersonalCompareResponse)
    item = body["items"][0]
    assert {"scores", "quality", "cohort", "hard", "rent_context", "confirm"} <= set(item)


def test_favorites_contract() -> None:
    body = client.get("/api/favorites").json()
    assert set(body) == _keys(FavoriteList)


def test_conversations_contract() -> None:
    listing = client.get("/api/conversations").json()
    assert set(listing) == {"items"}
    detail = client.get("/api/conversations/1").json()
    assert set(detail) == {"id", "title", "messages"}
    message = detail["messages"][0]
    assert set(message) == {
        "id",
        "role",
        "content",
        "cards",
        "comparison",
        "rent_comparison",
        "relaxations",
        "cards_total",
    }


def test_assistant_more_contract() -> None:
    body = client.post(
        "/api/assistant/more",
        json={"conversation_id": 1, "message_id": 1, "page": 2},
        headers=ORIGIN,
    ).json()
    assert set(body) == {"items", "total", "page", "page_size"}


def test_csrf_rejects_missing_origin() -> None:
    response = client.put("/api/favorites/7")
    assert response.status_code == 403


def test_favorites_require_login() -> None:
    app.dependency_overrides.pop(get_current_user)

    def _unauthorized():
        raise HTTPException(status_code=401, detail="請先登入")

    app.dependency_overrides[get_current_user] = _unauthorized
    assert client.get("/api/favorites").status_code == 401


def test_default_page_size_fills_card_grid() -> None:
    # 結果卡片是 1／2／3 欄的 grid；每頁筆數不是欄數倍數時，最後一排會留空格。
    page_size = SearchRequest().page_size
    assert page_size == 18
    assert page_size % 2 == 0 and page_size % 3 == 0


def test_unknown_listing_returns_404() -> None:
    response = client.get("/api/listings/999999999")
    assert response.status_code == 404
