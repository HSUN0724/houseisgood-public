"""AI 助手的純函式測試（不需資料庫、不呼叫 Gemini）。"""

import json

import pytest
from fastapi import HTTPException

from backend.schemas.search import DISTRICTS_BY_CITY, KIND_BY_LABEL, SearchRequest
from backend.security import rate_limit
from backend.services import assistant_prompts as prompts
from backend.services.assistant_service import (
    AssistantService,
    InvalidRequestError,
    criteria_from_args,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("改成租金一萬", "一萬"),
        ("預算 8000", "8000"),
        ("月租 15,000", "15,000"),
        ("租金一萬以上", None),
        ("預算 8000 以下", None),
        ("租屋補助 2025", None),
        ("租金一萬到兩萬", None),
        ("我想找大安區的房子", None),
    ],
)
def test_ambiguous_rent(text: str, expected: str | None) -> None:
    assert prompts.ambiguous_rent(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("你好", True),
        ("哈囉！", True),
        ("hello~~", True),
        ("你好，我想找大安區的房子", False),
        ("", False),
    ],
)
def test_is_greeting(text: str, expected: bool) -> None:
    assert prompts.is_greeting(text) is expected


def test_rental_related() -> None:
    assert prompts.rental_related("大安區套房") is True
    assert prompts.rental_related("幫我寫一首詩") is False


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("我要5筆房源資料", 5),
        ("請列出五筆", 5),
        ("大安區10/28當天發布的5間房源", 5),
        ("推薦兩間大安區套房", 2),
        ("我想找3房2廳", None),
        ("需要兩間臥室", None),
        ("大安區套房", None),
    ],
)
def test_requested_listing_count(text: str, expected: int | None) -> None:
    assert prompts.requested_listing_count(text) == expected


def test_compare_reference() -> None:
    assert prompts.compare_reference("幫我比較前兩間") is True
    assert prompts.compare_reference("這幾間差在哪") is True
    assert prompts.compare_reference("大安區有哪些房子") is False


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("我想找廁所有排風扇", True),
        ("我想找廁所，要有排風扇", True),
        ("我想找浴室有對外窗", True),
        ("我想找廁所沒有窗戶", True),
        ("我想找房間有電視", True),
        ("我想找房間裡面有電視", True),
        ("我想找廚房有冷氣", True),
        ("我想找客廳有沙發", True),
        ("我想找陽台有洗衣機", True),
        ("我想找有窗戶的浴室", True),
        ("我想找有電視的房間", True),
        ("我想找有冷氣的房間，預算一萬", True),
        ("我想找有窗戶的整層住家", False),
        ("我想找大安區有電梯的房子", False),
        ("我想找套房有洗衣機", False),
        ("我想找雅房有冷氣", False),
        ("我想找廁所", False),
        ("我想找廁所通風好", False),
        ("我想找廁所附近有捷運", False),
        ("我想找有排風扇的房子", False),
    ],
)
def test_room_scoped_object(text: str, expected: bool) -> None:
    assert prompts.room_scoped_object(text) is expected


def test_criteria_maps_labels_and_aliases() -> None:
    criterion = criteria_from_args(
        {
            "rent_max": 20000,
            "districts": ["大安區"],
            "rental_types": ["獨立套房"],
            "furniture": [
                {"label": "bathtub", "role": "required"},
                {"label": "sofa", "role": "preferred"},
            ],
            "keywords": ["隔音"],
        }
    )
    assert criterion.rent_max == 20000
    assert criterion.districts == ["大安區"]
    assert criterion.rental_types == [KIND_BY_LABEL["獨立套房"]]
    assert criterion.furniture[0].label == "bathtub"
    # 模型若吐出已移除的家具標籤，會轉到 591 設備欄位。
    assert any(item.label == "has_sofa" for item in criterion.amenities)
    assert criterion.keywords == ["隔音"]


def test_criteria_uses_requested_result_limit() -> None:
    assert criteria_from_args({"result_limit": 5}).page_size == 5
    assert criteria_from_args({"result_limit": 99}).page_size == 6
    assert criteria_from_args({"result_limit": 0}).page_size == 1


def test_criteria_keeps_requested_result_limit_on_followup() -> None:
    defaults = criteria_from_args(
        {"districts": ["大安區"], "result_limit": 5}
    )

    followup = criteria_from_args({"rent_max": 20000}, defaults)

    assert followup.page_size == 5
    assert followup.districts == ["大安區"]
    assert followup.rent_max == 20000


def test_criteria_ignores_unknown_district_and_type() -> None:
    criterion = criteria_from_args({"districts": ["東京"], "rental_types": ["城堡"]})
    assert criterion.districts == []
    assert criterion.rental_types == []


def test_criteria_maps_near_place_with_default_distance() -> None:
    criterion = criteria_from_args({"districts": ["中正區"], "near_place": " 麥當勞 "})
    assert criterion.near_place == "麥當勞"
    assert criterion.near_places == ["麥當勞"]
    assert criterion.near_distance_m == 500

    near = criteria_from_args({"near_place": "便利商店", "near_distance_m": 1200})
    assert near.near_distance_m == 1200

    assert criteria_from_args({}).near_place is None


def test_criteria_maps_multiple_near_places_and_match_mode() -> None:
    criterion = criteria_from_args(
        {"near_places": ["消防局", "麥當勞"], "near_distance_m": 800}
    )
    assert criterion.near_places == ["消防局", "麥當勞"]
    assert criterion.near_match == "all"
    assert criterion.near_distance_m == 800

    any_criterion = criteria_from_args(
        {"near_places": ["消防局", "麥當勞"], "near_match": "any"}
    )
    assert any_criterion.near_match == "any"


def test_criteria_keeps_previous_near_places_when_model_sends_full_list() -> None:
    default = criteria_from_args({"near_places": ["消防局"]})
    merged = criteria_from_args(
        {"near_places": ["消防局", "麥當勞"]}, default
    )
    assert merged.near_places == ["消防局", "麥當勞"]


def test_criteria_replaces_near_places_with_legacy_single_field() -> None:
    default = criteria_from_args({"near_places": ["消防局", "麥當勞"]})
    merged = criteria_from_args({"near_place": "便利商店"}, default)
    assert merged.near_places == ["便利商店"]


def test_criteria_expands_city_names() -> None:
    criterion = criteria_from_args({"districts": ["台北市"]})
    assert set(criterion.districts) == set(DISTRICTS_BY_CITY["台北市"])


def test_criteria_maps_updated_time_search() -> None:
    criterion = criteria_from_args(
        {
            "updated_after": "2026-11-01T00:00:00+08:00",
            "updated_before": "2026-11-03T23:59:59+08:00",
            "sort_by": "updated_at_desc",
        }
    )

    assert criterion.updated_after.isoformat() == "2026-11-01T00:00:00+08:00"
    assert criterion.updated_before.isoformat() == "2026-11-03T23:59:59+08:00"
    assert criterion.sort_by == "updated_at_desc"


def test_criteria_maps_single_updated_date_to_taipei_day() -> None:
    criterion = criteria_from_args(
        {"updated_on": "2026-10-28", "districts": ["大安區"]}
    )

    assert criterion.updated_after.isoformat() == "2026-10-28T00:00:00+08:00"
    assert criterion.updated_before.isoformat() == "2026-10-28T23:59:59.999999+08:00"
    assert criterion.sort_by == "updated_at_desc"
    assert criterion.districts == ["大安區"]
    dumped = criterion.model_dump(mode="json")
    assert dumped["updated_after"] == "2026-10-28T00:00:00+08:00"
    json.dumps(dumped)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("大安區10/28當天發布的5間房源", True),
        ("找2026-10-28上架的套房", True),
        ("10月28日房東更新的房源", True),
        ("10/28的大安區房源", False),
        ("最近更新的房源", False),
    ],
)
def test_updated_date_query(text: str, expected: bool) -> None:
    assert prompts.updated_date_query(text) is expected


def test_criteria_from_page_are_defaults_for_assistant_search() -> None:
    defaults = SearchRequest(
        districts=["大安區"],
        rent_max=20000,
        rental_types=[2],
        amenities=[{"label": "has_elevator", "role": "required"}],
        renovation_tiers=["standard"],
        page=3,
        page_size=18,
    )

    criterion = criteria_from_args({}, defaults)

    assert criterion.districts == ["大安區"]
    assert criterion.rent_max == 20000
    assert criterion.rental_types == [2]
    assert criterion.amenities[0].label == "has_elevator"
    assert criterion.renovation_tiers == ["standard"]
    assert criterion.page == 1
    assert criterion.page_size == 6


def test_chat_arguments_override_page_defaults() -> None:
    defaults = SearchRequest(districts=["大安區"], rent_max=20000)

    criterion = criteria_from_args(
        {"districts": ["信義區"], "rent_max": 25000}, defaults
    )

    assert criterion.districts == ["信義區"]
    assert criterion.rent_max == 25000


def test_chat_equipment_override_replaces_page_equipment() -> None:
    defaults = SearchRequest(
        furniture=[{"label": "bathtub", "role": "required"}],
        amenities=[{"label": "has_elevator", "role": "required"}],
    )

    criterion = criteria_from_args(
        {"furniture": [{"label": "refrigerator", "role": "required"}]},
        defaults,
    )

    assert criterion.furniture == []
    assert [item.label for item in criterion.amenities] == ["has_refrigerator"]


def test_page_criteria_note_tells_model_to_search_directly() -> None:
    note = AssistantService._criteria_note(
        {"districts": ["大安區"], "rent_max": 20000}
    )

    assert "不得聲稱無法讀取網頁篩選" in note
    assert "直接呼叫 search_listings" in note


def test_criteria_note_mentions_previous_conditions() -> None:
    note = prompts.title("  大安區套房  ")
    assert note == "大安區套房"


def test_rate_limit_blocks_after_limit(monkeypatch) -> None:
    key = "test-user"
    for _ in range(2):
        rate_limit.check("test-bucket", key, limit=2, window_seconds=60)
    with pytest.raises(HTTPException) as error:
        rate_limit.check("test-bucket", key, limit=2, window_seconds=60)
    assert error.value.status_code == 429
    assert "Retry-After" in error.value.headers


def test_tool_declarations_cover_all_tools() -> None:
    names = {tool["name"] for tool in prompts.TOOL_DECLS}
    assert names == {
        "search_listings",
        "relax_search",
        "compare_listings",
        "rent_median",
        "listing_facilities",
        "nearby_nimby",
        "nearby_places",
    }


def test_search_listing_declaration_supports_multiple_near_places() -> None:
    tool = next(
        tool for tool in prompts.TOOL_DECLS if tool["name"] == "search_listings"
    )
    properties = tool["parameters"]["properties"]
    assert "near_places" in properties
    assert properties["near_match"]["enum"] == ["all", "any"]


def test_nearby_nimby_tool_delegates_and_validates() -> None:
    class FakeNimby:
        def query(self, **kwargs):
            return kwargs

    service = AssistantService(None, None, None, FakeNimby())

    result, extras = service._run_tool(
        "nearby_nimby", {"districts": ["大安區"], "radius_m": 500}
    )
    assert result["districts"] == ["大安區"]
    assert result["radius_m"] == 500
    assert extras == {}

    with pytest.raises(InvalidRequestError):
        service._run_tool("nearby_nimby", {})


def test_nearby_nimby_accepts_multiple_categories() -> None:
    class FakeNimby:
        def query(self, **kwargs):
            return kwargs

    service = AssistantService(None, None, None, FakeNimby())

    result, _ = service._run_tool(
        "nearby_nimby",
        {"districts": ["大安區"], "categories": ["funeral", "gas_station"]},
    )
    assert result["categories"] == ["funeral", "gas_station"]


def test_nearby_places_tool_delegates_and_validates() -> None:
    class FakePlaces:
        def query(self, **kwargs):
            return kwargs

    service = AssistantService(None, None, None, None, FakePlaces())

    result, extras = service._run_tool(
        "nearby_places",
        {"listing_ids": [1, 2], "places": ["麥當勞", "便利商店"], "radius_m": 500},
    )
    assert result["listing_ids"] == [1, 2]
    assert result["places"] == ["麥當勞", "便利商店"]
    assert result["radius_m"] == 500
    assert extras == {}

    with pytest.raises(InvalidRequestError):
        service._run_tool("nearby_places", {"listing_ids": [], "places": ["麥當勞"]})
    with pytest.raises(InvalidRequestError):
        service._run_tool("nearby_places", {"listing_ids": [1], "places": []})
    with pytest.raises(InvalidRequestError):
        service._run_tool(
            "nearby_places",
            {"listing_ids": [1], "places": ["麥當勞"], "radius_m": 5000},
        )


def test_nearby_places_accepts_districts_only_and_expands_city() -> None:
    class FakePlaces:
        def query(self, **kwargs):
            return kwargs

    service = AssistantService(None, None, None, None, FakePlaces())

    result, _ = service._run_tool(
        "nearby_places", {"districts": "台北市", "places": ["麥當勞"]}
    )
    assert set(result["districts"]) == set(prompts.DISTRICTS_BY_CITY["台北市"])
    assert result["listing_ids"] == []

    result, _ = service._run_tool(
        "nearby_places", {"districts": ["大安區"], "places": ["麥當勞"]}
    )
    assert result["districts"] == ["大安區"]


def test_nearby_nimby_expands_city_and_accepts_string_district() -> None:
    class FakeNimby:
        def query(self, **kwargs):
            return kwargs

    service = AssistantService(None, None, None, FakeNimby())

    result, _ = service._run_tool("nearby_nimby", {"districts": "台北市"})
    assert set(result["districts"]) == set(prompts.DISTRICTS_BY_CITY["台北市"])

    result, _ = service._run_tool("nearby_nimby", {"districts": ["大安區"]})
    assert result["districts"] == ["大安區"]
