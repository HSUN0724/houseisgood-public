"""收藏與對話的 service 層測試（假 repository，不需資料庫）。"""

from __future__ import annotations

import json

import pytest

from backend.services.assistant_service import (
    AssistantService,
    ConversationNotFoundError,
    InvalidRequestError,
)
from backend.services.favorite_service import FavoriteService, ListingNotFoundError
from tests.fakes import (
    FakeConversationRepository,
    FakeFavoriteRepository,
    FakeListingRepository,
    FakeListingService,
    FakeSearchService,
)


# ---------------------------------------------------------------------------
# 收藏
# ---------------------------------------------------------------------------


def _favorite_service(available: set[int]) -> tuple[FavoriteService, FakeFavoriteRepository]:
    favorites = FakeFavoriteRepository()
    service = FavoriteService(
        favorites, FakeListingRepository(available), FakeListingService()
    )
    return service, favorites


def test_favorite_add_then_list() -> None:
    service, favorites = _favorite_service({7, 8})
    service.add(1, 7)
    service.add(1, 8)
    assert favorites.listing_ids(1) == [8, 7]
    assert [card["id"] for card in service.list(1)["items"]] == [8, 7]


def test_favorite_add_is_idempotent() -> None:
    service, favorites = _favorite_service({7})
    service.add(1, 7)
    service.add(1, 7)
    assert favorites.rows == [(1, 7)]


def test_favorite_rejects_unavailable_listing() -> None:
    service, favorites = _favorite_service({7})
    with pytest.raises(ListingNotFoundError):
        service.add(1, 99)
    assert favorites.rows == []


def test_favorite_remove_is_idempotent() -> None:
    service, favorites = _favorite_service({7})
    service.add(1, 7)
    service.remove(1, 7)
    service.remove(1, 7)
    assert favorites.rows == []


def test_favorites_are_per_user() -> None:
    service, _ = _favorite_service({7, 8})
    service.add(1, 7)
    service.add(2, 8)
    assert [card["id"] for card in service.list(1)["items"]] == [7]
    assert [card["id"] for card in service.list(2)["items"]] == [8]


# ---------------------------------------------------------------------------
# 對話
# ---------------------------------------------------------------------------


def _assistant() -> tuple[AssistantService, FakeConversationRepository]:
    conversations = FakeConversationRepository()
    service = AssistantService(
        conversations, FakeSearchService(), FakeListingService()
    )
    return service, conversations


class TextResponse:
    """假的 Gemini 回應：直接給一段文字，不呼叫工具。"""

    def __init__(self, text: str) -> None:
        self.text = text

    def generate(self, **_kwargs):
        return {"candidates": [{"content": {"parts": [{"text": self.text}]}}]}


def test_chat_creates_conversation_and_persists(monkeypatch) -> None:
    service, conversations = _assistant()
    monkeypatch.setattr(
        "backend.integrations.gemini.generate",
        lambda **kwargs: {"candidates": [{"content": {"parts": [{"text": "你好，想找哪一區？"}]}}]},
    )

    from backend.schemas.assistant import ChatRequest

    events = list(service.chat_events(ChatRequest(message="我想找房"), user_id=1))
    assert events[0]["type"] == "status"
    assert events[-1]["type"] == "result"

    result = events[-1]
    assert result["conversation_id"] == 1
    assert result["messages"][-1]["content"] == "你好，想找哪一區？"
    assert len(conversations.rows[1]) == 2


def test_chat_rejects_other_users_conversation() -> None:
    service, conversations = _assistant()
    conversations.create(2, "別人的對話")
    from backend.schemas.assistant import ChatRequest

    with pytest.raises(ConversationNotFoundError):
        list(
            service.chat_events(
                ChatRequest(message="hi", conversation_id=1), user_id=1
            )
        )


def test_chat_answers_greeting_without_calling_model(monkeypatch) -> None:
    service, conversations = _assistant()

    def _boom(**_kwargs):
        raise AssertionError("問候不應呼叫 Gemini")

    monkeypatch.setattr("backend.integrations.gemini.generate", _boom)
    from backend.schemas.assistant import ChatRequest

    events = list(service.chat_events(ChatRequest(message="你好"), user_id=1))
    assert "WOW 挖屋" in events[-1]["messages"][-1]["content"]


def test_chat_rejects_room_scoped_object_without_calling_model(monkeypatch) -> None:
    service, _ = _assistant()

    def _boom(**_kwargs):
        raise AssertionError("房間內物件查找不應呼叫 Gemini")

    monkeypatch.setattr("backend.integrations.gemini.generate", _boom)
    from backend.schemas.assistant import ChatRequest

    events = list(
        service.chat_events(
            ChatRequest(message="我想找廁所有排風扇"), user_id=1
        )
    )
    message = events[-1]["messages"][-1]
    assert "不支援" in message["content"]
    assert "整間房子" in message["content"]
    assert message["cards"] == []


def test_chat_asks_back_ambiguous_rent(monkeypatch) -> None:
    service, _ = _assistant()
    monkeypatch.setattr(
        "backend.integrations.gemini.generate",
        lambda **kwargs: (_ for _ in ()).throw(AssertionError("不應呼叫 Gemini")),
    )
    from backend.schemas.assistant import ChatRequest

    events = list(service.chat_events(ChatRequest(message="改成租金一萬"), user_id=1))
    assert "以上" in events[-1]["messages"][-1]["content"]


def test_relax_applies_stored_suggestion(monkeypatch) -> None:
    service, conversations = _assistant()
    conversation = conversations.create(1, "找房")
    conversations.append(
        conversation,
        "我要大安區 1000 元",
        "找不到",
        {
            "cards": [],
            "relaxations": [
                {
                    "kind": "rent",
                    "description": "租金上限提高到 1200 元",
                    "criteria": {"rent_max": 1200},
                }
            ],
            "criteria": {"rent_max": 1000},
            "cards_total": 0,
        },
    )

    from backend.schemas.assistant import RelaxRequest

    result = service.relax(RelaxRequest(conversation_id=1, kind="rent"), user_id=1)
    assert result["messages"][-1]["role"] == "assistant"
    assert "已套用放寬" in result["messages"][-1]["content"]


def test_relax_without_suggestion_raises() -> None:
    service, conversations = _assistant()
    conversation = conversations.create(1, "找房")
    conversations.append(conversation, "hi", "hello", {"relaxations": []})

    from backend.schemas.assistant import RelaxRequest

    with pytest.raises(ConversationNotFoundError):
        service.relax(RelaxRequest(conversation_id=1, kind="rent"), user_id=1)


def test_more_cards_requires_saved_criteria() -> None:
    service, conversations = _assistant()
    conversation = conversations.create(1, "找房")
    rows = conversations.append(conversation, "hi", "hello", {"cards": []})

    from backend.schemas.assistant import MoreRequest

    with pytest.raises(InvalidRequestError):
        service.more_cards(
            MoreRequest(conversation_id=1, message_id=rows[-1].id, page=2), user_id=1
        )


def test_delete_conversation() -> None:
    service, conversations = _assistant()
    conversations.create(1, "找房")
    assert service.delete_conversation(1, 1) == {"ok": True}
    assert conversations.conversations == {}


@pytest.mark.parametrize("districts", [[], ["大安區", "信義區", "中山區"]])
@pytest.mark.parametrize("rental_types", [[], ["獨立套房"], ["獨立套房", "雅房"]])
def test_district_rent_comparison_uses_existing_median(monkeypatch, districts, rental_types):
    from backend.repositories.listing_repository import ListingRepository
    from backend.schemas.search import DISTRICTS
    from backend.services.search_service import SearchService

    # 使用正式 median 計算；只有資料庫讀取以測試樣本替代。
    samples = {"大安區": [10000, 20000, 90000], "信義區": [20000, 30000]}
    queried = []
    repository = ListingRepository(None)

    def rent_values(criterion):
        queried.append(criterion)
        return samples.get(criterion.districts[0], [])

    monkeypatch.setattr(repository, "rent_values", rent_values)
    service, _ = _assistant()
    service.search = SearchService(repository, FakeListingService())
    result, extras = service._run_tool("rent_median", {
        "group_by_district": True, "districts": districts, "rental_types": rental_types,
    })
    assert [item["district"] for item in result["items"]] == (districts or list(DISTRICTS))
    by_district = {item["district"]: item for item in result["items"]}
    assert by_district["大安區"]["median"] == 20000  # 不是平均數 40000
    assert by_district["信義區"]["median"] == 25000
    assert by_district["中山區"] == {"district": "中山區", "median": None, "count": 0}
    from backend.schemas.search import KIND_BY_LABEL

    assert all(query.rental_types == [KIND_BY_LABEL[kind] for kind in rental_types] for query in queried)
    assert bool(result["note"]) is (len(rental_types) != 1)
    assert extras["rent_comparison"] == result


def test_original_rent_median_has_no_chart():
    service, _ = _assistant()
    result, extras = service._run_tool("rent_median", {"districts": ["大安區"]})
    assert result["median"] == 15000
    assert result["count"] == 120
    assert extras == {}


def test_rent_chart_survives_stream_and_conversation_reload(monkeypatch):
    from backend.schemas.assistant import ChatRequest, ConversationDetail

    service, _ = _assistant()
    responses = iter([
        {"functionCall": {"name": "rent_median", "args": {
            "group_by_district": True, "districts": ["大安區", "信義區"],
        }}},
        {"text": "兩區租金中位數相同，請留意混合房型的差異。"},
    ])
    monkeypatch.setattr(service, "_call_gemini", lambda *_: {
        "candidates": [{"content": {"parts": [next(responses)]}}],
    })
    events = list(service.chat_events(ChatRequest(message="比較大安區與信義區租金"), 1))
    chart = events[-1]["messages"][-1]["rent_comparison"]
    assert len(chart["items"]) == 2
    detail = ConversationDetail.model_validate(service.get_conversation(1, 1))
    assert detail.messages[-1].rent_comparison.model_dump(exclude_unset=True) == chart
    assert detail.messages[-1].cards == []


@pytest.mark.parametrize("districts", [[], ["大安區"]])
@pytest.mark.parametrize("rental_types", [[], ["獨立套房", "雅房", "獨立套房"]])
def test_rental_type_comparison_separates_samples(monkeypatch, districts, rental_types):
    from backend.repositories.listing_repository import ListingRepository
    from backend.schemas.search import DISTRICTS, KIND_LABELS
    from backend.services.search_service import SearchService

    samples = {1: [30000, 40000, 80000], 2: [10000, 20000], 3: [], 4: [6000]}
    queried = []
    repository = ListingRepository(None)

    def rent_values(criterion):
        queried.append(criterion)
        assert len(criterion.rental_types) == 1
        return samples[criterion.rental_types[0]]

    monkeypatch.setattr(repository, "rent_values", rent_values)
    service, _ = _assistant()
    service.search = SearchService(repository, FakeListingService())
    result, extras = service._run_tool("rent_median", {
        "group_by_rental_type": True, "districts": districts, "rental_types": rental_types,
    })
    assert result["group_by"] == "rental_type"
    assert result["districts"] == (districts or list(DISTRICTS))
    expected = ["獨立套房", "雅房"] if rental_types else list(KIND_LABELS.values())
    assert result["rental_types"] == expected
    by_kind = {item["rental_type"]: item for item in result["items"]}
    assert by_kind["獨立套房"] == {"rental_type": "獨立套房", "median": 15000, "count": 2}
    assert by_kind["雅房"] == {"rental_type": "雅房", "median": 6000, "count": 1}
    if not rental_types:
        assert by_kind["整層住家"]["median"] == 40000
        assert by_kind["分租套房"] == {"rental_type": "分租套房", "median": None, "count": 0}
    assert all(query.districts == result["districts"] for query in queried)
    assert extras["rent_comparison"] == result


def test_rent_comparison_rejects_two_grouping_modes():
    service, _ = _assistant()
    with pytest.raises(InvalidRequestError):
        service._run_tool("rent_median", {"group_by_district": True, "group_by_rental_type": True})


def test_rental_type_followup_carries_stored_context(monkeypatch):
    import json
    from backend.schemas.assistant import ChatRequest, ConversationDetail
    from backend.schemas.search import DISTRICTS

    service, _ = _assistant()
    requests = []
    responses = iter([
        {"functionCall": {"name": "rent_median", "args": {
            "group_by_rental_type": True, "rental_types": ["獨立套房", "雅房"],
        }}},
        {"functionCall": {"name": "rent_median", "args": {
            "group_by_rental_type": True, "districts": ["大安區"],
            "rental_types": ["獨立套房", "雅房"],
        }}},
    ])

    def generate(contents, *_):
        requests.append(json.loads(json.dumps(contents)))
        return {"candidates": [{"content": {"parts": [next(responses)]}}]}

    monkeypatch.setattr(service, "_call_gemini", generate)
    first = list(service.chat_events(ChatRequest(message="台北市獨立套房與雅房租金差多少"), 1))[-1]
    second = list(service.chat_events(ChatRequest(
        message="那只看大安區呢？", conversation_id=first["conversation_id"],
    ), 1))[-1]
    # 檢查送給模型的歷史有結構化條件，不只依賴回覆文字提及房型。
    assert len(requests) == 2  # 每輪只讓模型判斷工具，不再呼叫模型整理統計文字。
    history_text = requests[1][1]["parts"][0]["text"]
    context = json.loads(history_text.split("本輪租金比較條件：")[1])
    assert context == {
        "group_by": "rental_type", "districts": list(DISTRICTS),
        "rental_types": ["獨立套房", "雅房"],
    }
    chart = second["messages"][-1]["rent_comparison"]
    assert chart["districts"] == ["大安區"]
    detail = ConversationDetail.model_validate(service.get_conversation(first["conversation_id"], 1))
    assert detail.messages[-1].rent_comparison.model_dump(exclude_unset=True) == chart


@pytest.mark.parametrize("mode", ["group_by_district", "group_by_rental_type"])
@pytest.mark.parametrize("empty", [False, True])
def test_completed_statistics_do_not_wait_for_another_model_call(monkeypatch, mode, empty):
    from backend.schemas.assistant import ChatRequest

    service, _ = _assistant()
    calls = []

    def generate(*_):
        calls.append(True)
        if len(calls) > 1:
            raise AssertionError("完成統計後不應再等待可能超時的模型呼叫")
        return {"candidates": [{"content": {"parts": [{"functionCall": {
            "name": "rent_median", "args": {mode: True},
        }}]}}]}

    monkeypatch.setattr(service, "_call_gemini", generate)
    if empty:
        monkeypatch.setattr(service.search, "rent_median", lambda _: {"median": None, "count": 0})
    events = list(service.chat_events(ChatRequest(message="比較租金中位數"), 1))
    assert len(calls) == 1
    assert events[-1]["type"] == "result"
    message = events[-1]["messages"][-1]
    assert message["rent_comparison"] is not None
    assert ("查無" if empty else "15,000 元") in message["content"]


def test_listing_search_still_uses_model_to_compose_reply(monkeypatch):
    from backend.schemas.assistant import ChatRequest

    service, _ = _assistant()
    responses = iter([
        {"functionCall": {"name": "search_listings", "args": {
            "districts": ["大安區"], "rent_max": 15000, "rental_types": ["獨立套房"],
        }}},
        {"text": "以下是符合需求的套房。"},
    ])
    monkeypatch.setattr(service, "_call_gemini", lambda *_: {
        "candidates": [{"content": {"parts": [next(responses)]}}],
    })
    result = list(service.chat_events(ChatRequest(message="幫我找大安區 15000 元以下的套房"), 1))[-1]
    assert result["messages"][-1]["content"] == "以下是符合需求的套房。"
    assert result["messages"][-1]["cards"]
    assert result["messages"][-1]["rent_comparison"] is None


def test_date_search_retries_when_model_claims_filter_is_unsupported(monkeypatch):
    from backend.schemas.assistant import ChatRequest

    service, conversations = _assistant()
    responses = iter([
        {"text": "系統目前沒有提供指定發布日期的篩選欄位。"},
        {"functionCall": {"name": "search_listings", "args": {
            "districts": ["大安區"], "updated_on": "2026-10-28",
        }}},
        {"text": "以下是 10 月 28 日最後更新的房東房源。"},
    ])
    monkeypatch.setattr(service, "_call_gemini", lambda *_: {
        "candidates": [{"content": {"parts": [next(responses)]}}],
    })

    result = list(service.chat_events(
        ChatRequest(message="大安區10/28當天發布的5間房源"), 1
    ))[-1]

    message = result["messages"][-1]
    assert message["content"] == "以下是 10 月 28 日最後更新的房東房源。"
    assert message["cards"]
    criteria = conversations.rows[1][-1].payload["criteria"]
    assert criteria["updated_after"] == "2026-10-28T00:00:00+08:00"
    assert criteria["updated_before"] == "2026-10-28T23:59:59.999999+08:00"
    assert criteria["page_size"] == 5
    json.dumps(conversations.rows[1][-1].payload)
