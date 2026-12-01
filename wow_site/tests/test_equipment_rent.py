"""設備證據統計：在獨立記憶體資料庫驗證實際查詢、去重與分位數。"""

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from backend.config.settings import settings
from backend.repositories.listing_repository import ListingRepository
from backend.schemas.assistant import ChatRequest, ConversationDetail
from backend.schemas.search import SearchRequest
from backend.services.assistant_service import AssistantService, InvalidRequestError
from backend.services import assistant_prompts as prompts
from backend.services.listing_service import ListingService
from backend.services.search_service import SearchService
from tests.fakes import FakeConversationRepository


@pytest.fixture
def service(monkeypatch):
    monkeypatch.setattr(settings, "detection_min_confidence", 0.5)
    engine = create_engine("sqlite://")
    with Session(engine) as session:
        for schema in ["lateterm", "app", "wow"]:
            session.execute(text(f"ATTACH DATABASE ':memory:' AS {schema}"))
        for ddl in [
            "CREATE TABLE lateterm.listing (id INTEGER, rent INTEGER, kind INTEGER, fk_source_listing_id INTEGER)",
            "CREATE TABLE lateterm.source_listings (id INTEGER, source_listing_id INTEGER, is_active BOOLEAN)",
            "CREATE TABLE lateterm.ml_listing_features (source_listing_fk INTEGER, district TEXT, area_ping REAL, has_washing_machine BOOLEAN, "
            + ", ".join(f"{column} BOOLEAN" for column in prompts.LISTING_ONLY_EQUIPMENT.values()) + ")",
            "CREATE TABLE app.image_detections (listing_id INTEGER, position INTEGER, label TEXT, confidence REAL)",
            "CREATE TABLE wow.listing_photo_feature (listing_id INTEGER, position INTEGER, label TEXT, confidence REAL, model TEXT)",
            "CREATE TABLE wow.listing_detection (listing_id INTEGER, label TEXT, confidence REAL, PRIMARY KEY (listing_id, label))",
        ]:
            session.execute(text(ddl))
        # id 1：刊登證據；2：只有 YOLO 證據；3：低信心；4：未知；5：刊登證據。
        # 6–10 分別測試低租金、下架、其他區、其他房型與超高租金的排除。
        rents = [10000, 20000, 9000, 11000, 50000, 2000, 12000, 13000, 14000, 800000]
        for listing_id, rent in enumerate(rents, 1):
            session.execute(text("INSERT INTO lateterm.listing VALUES (:id, :rent, :kind, :source)"),
                            {"id": listing_id, "rent": rent, "kind": 1 if listing_id == 9 else 2, "source": 1000 + listing_id})
            session.execute(text("INSERT INTO lateterm.source_listings VALUES (:id, :source, :active)"),
                            {"id": listing_id, "source": 1000 + listing_id, "active": listing_id != 7})
            session.execute(text("INSERT INTO lateterm.ml_listing_features (source_listing_fk, district, area_ping, has_washing_machine) VALUES (:id, :district, :area, :present)"),
                            {"id": listing_id, "district": "松山區" if listing_id == 8 else "大安區",
                             "area": 15 if listing_id == 5 else 8, "present": True if listing_id in [1, 5] else None if listing_id == 4 else False})
        session.execute(text("INSERT INTO lateterm.ml_listing_features (source_listing_fk, district, area_ping, has_washing_machine) VALUES (1, '大安區', 8, 0)"))
        for equipment, column in prompts.LISTING_ONLY_EQUIPMENT.items():
            session.execute(text(f"UPDATE lateterm.ml_listing_features SET {column} = (source_listing_fk = 1)"))
            # 即使影像資料出現同名類別，新增八項仍只能使用 591 欄位。
            session.execute(text("INSERT INTO app.image_detections VALUES (2, 1, :label, 0.99)"), {"label": equipment})
        session.execute(text("INSERT INTO app.image_detections VALUES (2, 1, 'washing_machine', 0.9), (2, 2, 'washing_machine', 0.8), (3, 1, 'washing_machine', 0.1), (4, 1, 'refrigerator', 0.9)"))
        session.execute(text("INSERT INTO app.image_detections VALUES (8, 1, 'bathtub', 0.9)"))
        # 本站照片特徵：1 有乾濕分離；5 只有「已檢查」紀錄，不能算成有。
        session.execute(text("INSERT INTO wow.listing_photo_feature VALUES (1, 3, 'dry_wet_separation', 0.9, 'm'), (5, 2, 'bathroom_checked', 0.9, 'm')"))
        # 去重後的標籤表（正式環境由同步腳本建立，這裡照同樣的 SQL 產生）。
        session.execute(text(
            "INSERT INTO wow.listing_detection (listing_id, label, confidence) "
            "SELECT listing_id, label, max(confidence) FROM ("
            "SELECT listing_id, label, confidence FROM app.image_detections "
            "UNION ALL SELECT listing_id, label, confidence FROM wow.listing_photo_feature"
            ") GROUP BY listing_id, label"
        ))
        repository = ListingRepository(session)
        # 這個來源統計 fixture 只建立 591 表；房東公開查詢另外使用 Mock 驗證。
        monkeypatch.setattr(repository, "landlord_rows", lambda *args, **kwargs: [])
        listings = ListingService(repository)
        yield AssistantService(FakeConversationRepository(), SearchService(repository, listings), listings)
    engine.dispose()


def test_evidence_union_deduplication_and_quartiles(service):
    criterion = SearchRequest(districts=["大安區"], rental_types=[2])
    rows = service.search.repository.equipment_rent_values(criterion, "washing_machine", "has_washing_machine")
    assert sorted(tuple(row) for row in rows) == [
        (1, 10000, True), (2, 20000, True), (3, 9000, False), (4, 11000, False), (5, 50000, True),
    ]
    result = service.search.equipment_rent_stats(criterion, "washing_machine", "has_washing_machine")
    assert result == {
        "items": [
            {"equipment_status": "有設備證據", "count": 3, "median": 20000, "p25": 15000, "p75": 35000},
            {"equipment_status": "未確認有設備", "count": 2, "median": 10000, "p25": 9500, "p75": 10500},
        ],
        "median_difference": 10000,
    }


def test_site_photo_features_join_yolo_detections(service):
    repository = service.search.repository
    # 乾濕分離來自 wow.listing_photo_feature，與 app.image_detections 合併查詢。
    assert repository.counts([1, 2, 5], ("dry_wet_separation", "washing_machine")) == {
        1: {"dry_wet_separation"},
        2: {"washing_machine"},
    }
    present, evidence = repository.furniture_evidence(5)
    assert "bathroom_checked" not in present and evidence == {}
    criterion = SearchRequest(districts=["大安區"], rental_types=[2])
    rows = repository.equipment_rent_values(criterion, "dry_wet_separation", None)
    assert {row[0] for row in rows if row[2]} == {1}


def test_area_filter_single_sample_and_empty_groups(service):
    criterion = SearchRequest(districts=["大安區"], rental_types=[2], area_min=15, area_max=15)
    result = service.search.equipment_rent_stats(criterion, "washing_machine", "has_washing_machine")
    assert result["items"][0] == {
        "equipment_status": "有設備證據", "count": 1, "median": 50000, "p25": 50000, "p75": 50000,
    }
    assert result["items"][1]["count"] == 0
    assert result["items"][1]["p25"] is None
    assert result["median_difference"] is None
    result = service.search.equipment_rent_stats(criterion.model_copy(update={"districts": ["信義區"]}), "washing_machine", "has_washing_machine")
    assert all(item["count"] == 0 and item["median"] is None for item in result["items"])


def test_image_only_equipment_does_not_require_a_listing_flag(service):
    result = service.search.equipment_rent_stats(SearchRequest(districts=["大安區"], rental_types=[2]), "refrigerator", None)
    assert result["items"][0]["count"] == 1
    assert result["items"][0]["median"] == 11000


def test_tool_stream_history_and_no_second_model_call(service, monkeypatch):
    calls = []

    def generate(contents, *_):
        calls.append(contents)
        assert len(calls) <= 2  # 兩輪對話各一次工具判斷，不再等待文字生成。
        return {"candidates": [{"content": {"parts": [{"functionCall": {
            "name": "rent_median", "args": {
                "equipment": "washing_machine", "districts": ["大安區"], "rental_types": ["獨立套房"],
            },
        }}]}}]}

    monkeypatch.setattr(service, "_call_gemini", generate)
    first = list(service.chat_events(ChatRequest(message="大安區有洗衣機的獨立套房比較貴嗎"), 1))[-1]
    message = first["messages"][-1]
    assert "獨立套房：樣本不足" in message["content"]
    assert "不能認定設備造成" in message["content"]
    assert "未確認有設備不代表實際沒有" in message["content"]
    assert not any(term in message["content"] for term in ["P25", "P75", "差額", "YOLO", "信心", "插值", "去重", "+10,000"])
    assert [item["median"] for item in message["rent_comparison"]["items"]] == [20000, 10000]
    assert all(item["rental_type"] == "獨立套房" for item in message["rent_comparison"]["items"])
    detail = ConversationDetail.model_validate(service.get_conversation(first["conversation_id"], 1))
    assert detail.messages[-1].rent_comparison.model_dump(exclude_unset=True) == message["rent_comparison"]
    list(service.chat_events(ChatRequest(message="那只看 5 到 10 坪呢", conversation_id=first["conversation_id"]), 1))
    assert '"equipment": "washing_machine"' in calls[1][1]["parts"][0]["text"]


def test_songshan_bathtub_uses_image_evidence_and_simple_reply(service, monkeypatch):
    calls = []

    def generate(*_):
        calls.append(True)
        assert len(calls) == 1
        return {"candidates": [{"content": {"parts": [{"functionCall": {
            "name": "rent_median", "args": {"equipment": "bathtub", "districts": ["松山區"]},
        }}]}}]}

    monkeypatch.setattr(service, "_call_gemini", generate)
    events = list(service.chat_events(ChatRequest(message="松山區有浴缸的租金比較貴嗎？"), 1))
    message = events[-1]["messages"][-1]
    assert "松山區" in message["content"] and "浴缸" in message["content"]
    assert "查無資料，暫時無法比較" in message["content"]
    pair = [item for item in message["rent_comparison"]["items"] if item["rental_type"] == "獨立套房"]
    assert [item["count"] for item in pair] == [1, 0]
    assert pair[0]["median"] == 13000 and pair[1]["median"] is None
    assert "YOLO" not in message["content"]


def test_default_equipment_analysis_splits_all_rental_types(service):
    result, _ = service._run_tool("rent_median", {"equipment": "washing_machine", "districts": ["大安區"]})
    assert result["min_sample_count"] == 10
    assert len(result["items"]) == 8
    pairs = {kind: [item for item in result["items"] if item["rental_type"] == kind] for kind in result["rental_types"]}
    assert [item["count"] for item in pairs["整層住家"]] == [0, 1]
    assert [item["median"] for item in pairs["獨立套房"]] == [20000, 10000]
    assert all(item["median"] is None for item in pairs["雅房"])


def test_availability_query_rejects_old_statistics_and_old_equipment_filters(service, monkeypatch):
    from tests.fakes import FakeSearchService
    requested = []

    def search(criterion):
        requested.append(criterion)
        return FakeSearchService().search(criterion)

    monkeypatch.setattr(service.search, "search", search)
    responses = iter([
        {"functionCall": {"name": "rent_median", "args": {"equipment": "washing_machine"}}},
        {"functionCall": {"name": "search_listings", "args": {
            "districts": ["松山區"], "amenities": [{"label": "has_washing_machine", "role": "required"}],
        }}},
        {"functionCall": {"name": "search_listings", "args": {
            "districts": ["松山區"], "amenities": [{"label": "has_elevator", "role": "required"}],
        }}},
        {"text": "以下是松山區刊登有電梯的房源。"},
    ])
    monkeypatch.setattr(service, "_call_gemini", lambda *_: {"candidates": [{"content": {"parts": [next(responses)]}}]})
    # 先存上一輪設備分析，模擬從洗衣機比較轉為電梯查詢。
    conversation = service.conversations.create(1, "洗衣機比較")
    chart, _ = service._run_tool("rent_median", {"equipment": "washing_machine"})
    service.conversations.append(conversation, "洗衣機租金比較", "洗衣機比較結果", {"rent_comparison": chart})
    events = list(service.chat_events(ChatRequest(message="松山區有無電梯", conversation_id=conversation.id), 1))
    assert len(requested) == 1
    assert requested[0].districts == ["松山區"]
    assert [item.label for item in requested[0].amenities] == ["has_elevator"]
    assert events[-1]["messages"][-1]["rent_comparison"] is None
    assert "洗衣機" not in events[-1]["messages"][-1]["content"]


def test_new_equipment_overrides_previous_equipment(service, monkeypatch):
    responses = iter([
        {"functionCall": {"name": "rent_median", "args": {"equipment": "washing_machine"}}},
        {"functionCall": {"name": "rent_median", "args": {"equipment": "bathtub", "districts": ["松山區"]}}},
    ])
    monkeypatch.setattr(service, "_call_gemini", lambda *_: {"candidates": [{"content": {"parts": [next(responses)]}}]})
    events = list(service.chat_events(ChatRequest(message="松山區浴缸的租金比較貴嗎"), 1))
    assert events[-1]["messages"][-1]["rent_comparison"]["equipment"] == "bathtub"


@pytest.mark.parametrize("args", [{"equipment": "unknown"}, {"equipment": "washing_machine", "group_by_district": True}])
def test_invalid_equipment_arguments_are_rejected(service, args):
    with pytest.raises(InvalidRequestError):
        service._run_tool("rent_median", args)


def test_equipment_catalog_keeps_photo_equipment_and_adds_exactly_eight():
    # 原本 15 項，加上照片分類器推估的乾濕分離（dry_wet_separation）共 16 項。
    original = set(prompts.FURNITURE) | {"air_conditioner", "bed", "refrigerator", "sofa", "television", "washing_machine"}
    assert len(original) == 16
    assert prompts.LISTING_ONLY_EQUIPMENT == {
        "elevator": "has_elevator", "water_heater": "has_water_heater",
        "wardrobe": "has_wardrobe", "cable": "has_cable", "internet": "has_internet",
        "gas": "has_gas", "balcony": "has_balcony", "parking": "has_parking",
    }
    assert set(prompts.EQUIPMENT_LABELS) == original | set(prompts.LISTING_ONLY_EQUIPMENT)
    assert len(prompts.EQUIPMENT_LABELS) == 24
    tool = next(tool for tool in prompts.TOOL_DECLS if tool["name"] == "rent_median")
    assert set(tool["parameters"]["properties"]["equipment"]["enum"]) == set(prompts.EQUIPMENT_LABELS)


@pytest.mark.parametrize("equipment", prompts.LISTING_ONLY_EQUIPMENT)
def test_new_equipment_uses_only_listing_evidence(service, equipment):
    chart, _ = service._run_tool("rent_median", {"equipment": equipment, "districts": ["大安區"], "rental_types": ["獨立套房"]})
    assert [item["count"] for item in chart["items"]] == [1, 4]
    assert [item["median"] for item in chart["items"]] == [10000, 15500]
    assert chart["equipment_label"] == prompts.EQUIPMENT_LABELS[equipment]
    assert "YOLO" not in chart["scope"]


@pytest.mark.parametrize("name,equipment", [
    ("冷氣", "air_conditioner"), ("空調", "air_conditioner"),
    ("冰箱", "refrigerator"), ("電冰箱", "refrigerator"),
    ("電視", "television"), ("電視機", "television"),
    ("洗衣機", "washing_machine"), ("洗衣設備", "washing_machine"),
    ("天然瓦斯", "gas"), ("瓦斯爐", "stove"),
])
def test_equipment_synonyms(name, equipment):
    assert prompts.equipment_keys(f"有{name}的房子租金比較高嗎？") == [equipment]
    assert prompts.equipment_query_only(f"松山區有沒有{name}？")
    assert not prompts.equipment_query_only(f"有{name}比較貴嗎？")


@pytest.mark.parametrize("args", [{"equipment": "air_conditioner"}, {}])
def test_explicit_elevator_corrects_wrong_model_parameter_and_previous_equipment(service, monkeypatch, args):
    conversation = service.conversations.create(1, "洗衣機比較")
    old_chart, _ = service._run_tool("rent_median", {"equipment": "washing_machine"})
    service.conversations.append(conversation, "洗衣機租金比較", "洗衣機比較結果", {"rent_comparison": old_chart})
    monkeypatch.setattr(service, "_call_gemini", lambda *_: {"candidates": [{"content": {"parts": [{
        "functionCall": {"name": "rent_median", "args": args},
    }]}}]})
    events = list(service.chat_events(ChatRequest(message="有電梯的房子租金比較高嗎？", conversation_id=conversation.id), 1))
    message = events[-1]["messages"][-1]
    assert message["rent_comparison"]["equipment"] == "elevator"
    assert "電梯" in message["content"] and "冷氣" not in message["content"]
    assert sum(item["count"] for item in message["rent_comparison"]["items"] if item["equipment_status"] == "有設備證據") == 1


@pytest.mark.parametrize("question", ["那只看大安區呢？", "那改回全台北市呢？", "只看獨立套房", "那只看 5 到 10 坪呢"])
def test_scope_followup_accepts_existing_filters(question):
    assert prompts.equipment_scope_followup(question)


@pytest.mark.parametrize("question", ["有烘衣機的房子租金比較高嗎？", "那洗碗機呢？", "有桌椅比較貴嗎？"])
def test_unsupported_equipment_cannot_default_to_previous_or_model_equipment(service, monkeypatch, question):
    conversation = service.conversations.create(1, "洗衣機比較")
    old_chart, _ = service._run_tool("rent_median", {"equipment": "washing_machine"})
    service.conversations.append(conversation, "洗衣機租金比較", "洗衣機比較結果", {"rent_comparison": old_chart})
    equipment = next(name for name in ["烘衣機", "洗碗機", "桌椅"] if name in question)
    reply = f"目前尚未提供『{equipment}』的租金分析，你可以改問其他設備，例如：『有電梯的房子租金比較高嗎？』"
    responses = iter([{
        "functionCall": {"name": "rent_median", "args": {"equipment": "air_conditioner"}},
    }, {"text": reply}])
    monkeypatch.setattr(service, "_call_gemini", lambda *_: {"candidates": [{"content": {"parts": [next(responses)]}}]})
    monkeypatch.setattr(service, "_run_tool", lambda *_: pytest.fail("不支援設備不可執行其他設備統計"))
    events = list(service.chat_events(ChatRequest(message=question, conversation_id=conversation.id), 1))
    message = events[-1]["messages"][-1]
    assert message["rent_comparison"] is None
    assert message["content"] == reply


def test_scope_followup_preserves_equipment_even_if_model_supplies_wrong_one(service, monkeypatch):
    conversation = service.conversations.create(1, "洗衣機比較")
    old_chart, _ = service._run_tool("rent_median", {"equipment": "washing_machine"})
    service.conversations.append(conversation, "洗衣機租金比較", "洗衣機比較結果", {"rent_comparison": old_chart})
    monkeypatch.setattr(service, "_call_gemini", lambda *_: {"candidates": [{"content": {"parts": [{
        "functionCall": {"name": "rent_median", "args": {"equipment": "elevator", "districts": ["大安區"]}},
    }]}}]})
    events = list(service.chat_events(ChatRequest(message="那只看大安區呢？", conversation_id=conversation.id), 1))
    chart = events[-1]["messages"][-1]["rent_comparison"]
    assert chart["equipment"] == "washing_machine" and chart["districts"] == ["大安區"]


def test_photo_detections_pushes_filters_into_both_union_branches() -> None:
    """label／listing_id／信心門檻必須寫進 UNION ALL 的兩個分支。

    外層條件不會被 PostgreSQL 推進子查詢，會變成 Subquery Scan 的 Filter，
    等於每次都先掃完兩張表（實測 41 萬列）。這裡用編譯後的 SQL 守衛。
    """
    from sqlalchemy import select
    from sqlalchemy.dialects import postgresql

    from backend.repositories.listing_repository import photo_detections

    subquery = photo_detections(
        columns=("listing_id", "label"),
        labels=("window",),
        listing_ids=[1, 2],
        min_confidence=0.35,
    )
    sql = str(
        select(subquery).compile(
            dialect=postgresql.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )
    branches = sql.split("UNION ALL")
    assert len(branches) == 2
    for branch in branches:
        assert "label IN ('window')" in branch
        assert "listing_id IN (1, 2)" in branch
        assert "confidence >= 0.35" in branch
