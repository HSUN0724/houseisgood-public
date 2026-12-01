"""只用記憶體物件與替身；禁止連線資料庫、SeaweedFS，不建立測試 DB。"""

import io
import json
import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.engine import Engine
from sqlalchemy.dialects import postgresql

from backend.config.settings import settings
from backend.deps import get_landlord_service, get_session
from backend.main import app
from backend.models.house import House, HouseFacility, HouseFeature, HouseImage, HouseText, LandlordListing
from backend.persistence.storage.seaweedfs import SeaweedFSStorage
from backend.repositories.landlord_repository import LandlordRepository
from backend.routers.auth import get_current_user
from backend.schemas.landlord import (
    LandlordForm, LISTING_FACILITIES, MAX_IMAGE_BYTES, LIVING_AMENITIES,
    LANDLORD_LIVING_CATEGORY, LANDLORD_LIVING_NOTES_CATEGORY, LANDLORD_TRANSIT_CATEGORY,
)
from backend.services.landlord_service import LandlordError, LandlordService, validate_image
from scripts.ingest import convert, parse_pattern


def form(**changes):
    return LandlordForm.model_validate({
        "request_key": str(uuid4()), "title": "測試表單", "kind": 2,
        "district": "大安區", "address": "測試路1號", "floor": 3, "total_floor": 5,
        "area_ping": 8, "bedrooms": 1, "living_rooms": 0, "bathrooms": 1,
        "balcony_count": 0, "has_elevator": False, "rent": 15000,
        "deposit": 30000, "management_fee": 0, "rental_period_months": 12, "rent_includes": ["無"],
        "facilities": ["table", "chair", "has_refrigerator"],
        "cooking_allowed": False, "pet_allowed": False, "rental_subsidy": True,
        "description": "測試物件，不寫入資料庫", "additional_notes": "",
        "contact_name": "測試聯絡人", "contact_phone": "0912-345-678",
        "contact_role": "landlord", "contact_hours": "平日晚上",
        "living_amenities": ["mrt", "park"], "living_notes": "房東自填，未經驗證",
        "image_order": ["new:0"], **changes,
    })


def photo(format="PNG"):
    from PIL import Image
    output = io.BytesIO()
    Image.new("RGB", (8, 8)).save(output, format=format)
    return output.getvalue()


class MemoryStorage:
    def __init__(self):
        self.objects, self.deleted = {}, []
        self.fail_on_put = None

    def put(self, key, data, content_type):
        if self.fail_on_put and len(self.objects) >= self.fail_on_put:
            raise RuntimeError("模擬上傳失敗")
        self.objects[key] = data

    def url(self, key):
        return f"https://storage.invalid/{key}"

    def delete(self, key):
        self.deleted.append(key)
        self.objects.pop(key, None)


class MemoryRepository(LandlordRepository):
    def __init__(self):
        super().__init__(Mock())  # SQL 僅交給 Mock，不執行。
        self.rows = {}
        self.detection_rows = []

    def new_landlord_listing(self, user_id, payload):
        house_id = len(self.rows) + 100
        now = datetime.now(timezone.utc)
        house = House(id=house_id, source="landlord", source_listing_id=house_id, is_active=False)
        house.feature = HouseFeature(house_id=house_id)
        row = LandlordListing(house_id=house_id, owner_user_id=user_id, request_key=payload.request_key,
                              status="unpublished", analysis_status="pending", house=house, created_at=now, updated_at=now)
        self.rows[house_id] = row
        return row

    def landlord_detection_rows(self, row):
        keys = {image.storage_key for image in row.house.images}
        return [(d, conf) for d, conf in self.detection_rows
                if d.house_id == row.house_id and d.storage_key in keys
                and (d.run_id == row.analysis_run_id if row.analysis_run_id else row.analysis_status == "done")]

    def owned_listing(self, user_id, house_id, **_):
        row = self.rows.get(house_id)
        return row if row and row.owner_user_id == user_id else None

    def owned_listings(self, user_id):
        return [row for row in self.rows.values() if row.owner_user_id == user_id]

    def owned_request(self, user_id, request_key):
        return next((row for row in self.owned_listings(user_id) if row.request_key == request_key), None)

    def update_landlord_fields(self, row, payload):
        previous_calls = len(self.session.add_all.call_args_list)
        super().update_landlord_fields(row, payload)
        added = [item for call in self.session.add_all.call_args_list[previous_calls:] for item in call.args[0]]
        # 使用真正 repository 產生的標籤，避免替身漏掉桌椅、陽台等衍生資料。
        row.house.facilities = [item for item in row.house.facilities if item.source == "vision"] + [
            item for item in added if isinstance(item, HouseFacility)
        ]
        row.house.texts = [item for item in row.house.texts if item.category not in (
            LANDLORD_LIVING_CATEGORY, LANDLORD_LIVING_NOTES_CATEGORY, LANDLORD_TRANSIT_CATEGORY, "landlord_terms",
        )] + [item for item in added if isinstance(item, HouseText)]
        if payload.living_notes:
            row.house.texts.append(HouseText(house_id=row.house_id, category=LANDLORD_LIVING_NOTES_CATEGORY,
                                            sort_order=0, line_text=payload.living_notes))

    def replace_landlord_images(self, row, images):
        row.house.images = [HouseImage(house_id=row.house_id, sort_order=index, media_type="photo", **image)
                            for index, image in enumerate(images)]

    def clear_landlord_vision(self, row):
        super().clear_landlord_vision(row)
        row.house.facilities = [item for item in row.house.facilities if item.source != "vision"]


@pytest.fixture(autouse=True)
def block_external_services(monkeypatch):
    def forbidden(*_, **__):
        pytest.fail("本測試不得連線真實資料庫或 SeaweedFS")
    monkeypatch.setattr(Engine, "connect", forbidden)
    for method in ("put", "get", "delete"):
        monkeypatch.setattr(SeaweedFSStorage, method, forbidden)
    monkeypatch.setattr(settings, "landlord_enabled", True)
    monkeypatch.setattr(settings, "detection_enabled", False)
    monkeypatch.setattr(settings, "landlord_nsfw_enabled", False)


@pytest.fixture
def service():
    # 影像證據查詢由 DetectionRepository 負責；替身同時提供該介面。
    repository = MemoryRepository()
    return LandlordService(repository, Mock(), MemoryStorage(), detections=repository)


def test_create_edit_and_withdraw_keep_evidence_separate(service):
    payload = form(image_order=["new:1", "new:0"])
    result = service.save(7, payload, [(photo(), "image/png"), (photo("JPEG"), "image/jpeg")])
    row = service.repository.rows[result.house_id]
    assert result.detail.status == "unpublished" and row.house.is_active is False
    assert result.detail.images[0].url.endswith(".jpg")
    assert row.house.feature.has_table is True
    assert {item.tag for item in row.house.facilities} == {"桌子", "椅子", "桌椅", "冰箱"}
    assert all(item.source == "listing" for item in row.house.facilities)
    assert result.detail.form.deposit == 30000 and result.detail.form.rental_subsidy is True
    assert result.detail.form.contact_phone == row.contact_phone == "0912345678"
    assert result.detail.form.living_amenities == ["mrt", "park"]
    assert result.detail.form.living_notes == "房東自填，未經驗證"
    assert row.house.identity_text is None  # 不把房東聯絡身分寫成租客限制。
    row.house.facilities.append(HouseFacility(house_id=row.house_id, source="vision", sort_order=0, tag="浴缸"))
    original_key = row.house.images[1].storage_key
    edited = service.save(7, form(request_key=payload.request_key, facilities=["table"], image_order=["existing:1"]), [], row.house_id)
    assert len(edited.detail.images) == 1 and row.house.images[0].storage_key == original_key
    assert not any(item.source == "vision" for item in row.house.facilities)
    assert {item.tag for item in row.house.facilities} == {"桌子"}
    assert not service.storage.deleted
    service.withdraw(7, row.house_id)
    assert row.status == "withdrawn" and row.house.is_active is False
    assert service.list(8) == {"items": []}


@pytest.mark.parametrize("kind,pattern,expected", [
    (1, "2房1廳1衛", "standard"), (2, "獨立套房", "suite"),
    (3, "分租套房", "shared_suite"), (4, "雅房", "shared_room"),
])
def test_layout_uses_existing_591_categories_without_overwriting_room_counts(service, kind, pattern, expected):
    payload = form(kind=kind, bedrooms=2, living_rooms=1, bathrooms=2)
    result = service.save(7, payload, [(photo(), "image/png")])
    feature = service.repository.rows[result.house_id].house.feature
    assert feature.layout_type == expected == parse_pattern(pattern, kind)["layout_type"]
    assert (feature.bedrooms, feature.living_rooms, feature.bathrooms) == (2, 1, 2)
    # 編輯切換房型時也要更新，不沿用上一個分類。
    next_kind = kind % 4 + 1
    service.save(7, form(request_key=payload.request_key, kind=next_kind, image_order=["existing:0"]), [], result.house_id)
    assert feature.layout_type == {1: "standard", 2: "suite", 3: "shared_suite", 4: "shared_room"}[next_kind]


@pytest.mark.parametrize("facilities,expected", [
    ([], None), (["table"], None), (["chair"], None), (["table", "chair"], True),
])
def test_table_chair_evidence_preserves_separate_fields(service, facilities, expected):
    result = service.save(7, form(facilities=facilities), [(photo(), "image/png")])
    row = service.repository.rows[result.house_id]
    tags = {item.tag for item in row.house.facilities}
    assert row.house.feature.has_table is expected
    assert ("桌椅" in tags) is (expected is True)
    assert ("桌子" in tags) is ("table" in facilities)
    assert ("椅子" in tags) is ("chair" in facilities)
    assert result.detail.form.facilities == facilities


@pytest.mark.parametrize("count", [0, 1, 3])
def test_balcony_count_flag_and_591_tag_agree(service, count):
    payload = form(balcony_count=count)
    result = service.save(7, payload, [(photo(), "image/png")])
    row = service.repository.rows[result.house_id]
    tags = [item.tag for item in row.house.facilities]
    assert row.house.feature.balcony_count == count
    assert row.house.feature.has_balcony is (count > 0)
    assert [tag for tag in tags if "陽台" in tag] == ([f"{count}陽台"] if count else [])
    converted = convert({"source_listing_id": 123, "source_url": "https://example.invalid/source", "facility_text": tags})
    assert converted["feature"]["has_balcony"] is (count > 0)
    assert converted["feature"]["balcony_count"] == count
    edited = service.save(7, form(request_key=payload.request_key, balcony_count=0, image_order=["existing:0"]), [], row.house_id)
    assert edited.detail.form.balcony_count == 0 and row.house.feature.has_balcony is False
    assert not any("陽台" in item.tag for item in row.house.facilities)


def test_unchecked_equipment_stays_unknown_after_edit_and_does_not_change_vision(service):
    payload = form(facilities=list(LISTING_FACILITIES), has_elevator=True)
    result = service.save(7, payload, [(photo(), "image/png")])
    row = service.repository.rows[result.house_id]
    feature = row.house.feature
    flags = [key for key in LISTING_FACILITIES if key.startswith("has_")] + ["has_table", "has_elevator"]
    assert all(getattr(feature, key) is True for key in flags)
    row.house.facilities.append(HouseFacility(house_id=row.house_id, source="vision", sort_order=0, tag="冰箱"))
    edited = service.save(7, form(request_key=payload.request_key, facilities=[], has_elevator=False, image_order=["existing:0"]), [], row.house_id)
    assert all(getattr(feature, key) is None for key in flags)
    assert feature.has_parking is None
    assert edited.detail.form.facilities == [] and edited.detail.form.has_elevator is False
    assert [(item.source, item.tag) for item in row.house.facilities] == [("vision", "冰箱")]
    assert service.get(7, row.house_id).form.has_elevator is False
    assert feature.has_elevator is None


def test_existing_basic_fields_keep_the_591_normalized_format(service):
    payload = form(kind=1, rent=18000, area_ping=12.5, bedrooms=2, living_rooms=1,
                   pet_allowed=True, cooking_allowed=True, rental_period_months=6)
    result = service.save(7, payload, [(photo(), "image/png")])
    house = service.repository.rows[result.house_id].house
    source = convert({"source_listing_id": 123, "source_url": "https://example.invalid/source",
                      **{key: getattr(house, key) for key in ("kind", "rent", "pattern_text", "sqm_text", "floor_text", "full_address", "pet_text", "cook_text", "rental_period")}})
    for key in ("bedrooms", "living_rooms", "bathrooms", "area_ping", "rent_per_ping", "district",
                "floor_type", "current_floor_start", "current_floor_end", "total_floor", "floor_ratio",
                "is_basement", "is_rooftop_addition", "is_whole_building", "pet_allowed", "cooking_allowed", "rental_period_months"):
        assert getattr(house.feature, key) == source["feature"][key], key
    assert house.source == "landlord" and house.is_active is False
    assert result.detail.form.kind == 1 and result.detail.form.rent == 18000 and result.detail.form.area_ping == 12.5


def test_duplicate_submission_does_not_upload_again(service):
    payload = form()
    first = service.save(7, payload, [(photo(), "image/png")])
    second = service.save(7, payload, [(photo(), "image/png")])
    assert first.house_id == second.house_id and len(service.storage.objects) == 1


def test_ownership_checked_before_changes_or_upload(service):
    created = service.save(7, form(), [(photo(), "image/png")])
    before = dict(service.storage.objects)
    for operation in [lambda: service.get(8, created.house_id), lambda: service.withdraw(8, created.house_id),
                      lambda: service.save(8, form(), [(b"invalid", "image/png")], created.house_id)]:
        with pytest.raises(LandlordError) as error:
            operation()
        assert error.value.status_code == 404
    assert service.storage.objects == before


def test_upload_failure_rolls_back_and_cleans_only_new_keys(service):
    service.storage.fail_on_put = 1
    with pytest.raises(LandlordError, match="儲存失敗"):
        service.save(7, form(image_order=["new:0", "new:1"]), [(photo(), "image/png")] * 2)
    service.uow.rollback.assert_called_once()
    service.uow.commit.assert_not_called()
    assert not service.storage.objects
    assert all(key.startswith("landlord/") for key in service.storage.deleted)


def test_commit_failure_does_not_report_success(service):
    service.uow.commit.side_effect = RuntimeError("模擬交易失敗")
    with pytest.raises(LandlordError):
        service.save(7, form(), [(photo(), "image/png")])
    service.uow.rollback.assert_called_once()
    assert service.storage.objects and not service.storage.deleted


def test_background_snapshot_changes_only_when_photo_content_set_changes(service):
    payload = form(image_order=["new:0", "new:1"])
    result = service.save(7, payload, [(photo(), "image/png"), (photo(), "image/png")])
    row = service.repository.rows[result.house_id]
    assert result.detection_snapshot == tuple(sorted(image.storage_key for image in row.house.images))
    assert service.save(7, payload, []).detection_snapshot is None  # 已儲存的同一請求，不重新排工作。
    row.house.facilities.append(HouseFacility(house_id=row.house_id, source="vision", sort_order=0, tag="浴缸"))
    assert service.save(7, form(request_key=payload.request_key, image_order=["existing:0", "existing:1"], title="只改文字"), [], row.house_id).detection_snapshot is None
    assert any(item.source == "vision" for item in row.house.facilities)
    assert service.save(7, form(request_key=payload.request_key, image_order=["existing:1", "existing:0"]), [], row.house_id).detection_snapshot is None
    assert any(item.source == "vision" for item in row.house.facilities)
    assert service.save(7, form(request_key=payload.request_key, image_order=["existing:0", "existing:1", "new:0"]), [(photo(), "image/png")], row.house_id).detection_snapshot == tuple(sorted(image.storage_key for image in row.house.images))
    assert service.save(7, form(request_key=payload.request_key, image_order=["existing:0"]), [], row.house_id).detection_snapshot == (row.house.images[0].storage_key,)
    assert not any(item.source == "vision" for item in row.house.facilities)
    assert any(item.source == "listing" for item in row.house.facilities)


@pytest.mark.parametrize("change", [
    {"district": "仁愛區"}, {"kind": 8}, {"deposit": -1}, {"area_ping": float("nan")},
    {"floor": 6, "total_floor": 5}, {"title": " "}, {"facilities": ["unknown"]},
    {"image_order": []}, {"image_order": ["new:0", "new:0"]},
    {"owner_user_id": 8}, {"status": "published"}, {"detections": []},
    {"contact_name": " "}, {"contact_phone": "abc12345"}, {"contact_role": "broker"},
    {"living_amenities": ["unverified_custom"]},
    {"nearby_transit": [{"type": "airport", "station_name": "測試站"}]},
    {"nearby_transit": [{"type": "mrt", "station_name": " "}]},
    {"nearby_transit": [{"type": "bus", "station_name": "站" * 101}]},
    {"nearby_transit": [{"type": "train", "station_name": "台北車站", "distance": 10}]},
    {"nearby_transit": [{"type": "mrt", "station_name": "測試站"}] * 21},
])
def test_invalid_or_server_owned_fields_rejected(change):
    with pytest.raises(ValidationError):
        form(**change)


@pytest.mark.parametrize("data,mime", [(b"fake", "image/png"), (b"<svg/>", "image/svg+xml"), (b"", "image/jpeg")])
def test_invalid_images(data, mime):
    with pytest.raises(LandlordError):
        validate_image(data, mime)


def test_mime_mismatch_size_and_foreign_image_reference_rejected(service):
    with pytest.raises(LandlordError):
        validate_image(photo(), "image/jpeg")
    with pytest.raises(LandlordError):
        validate_image(b"x" * (MAX_IMAGE_BYTES + 1), "image/png")
    with pytest.raises(LandlordError):
        service.save(7, form(image_order=["existing:0"]), [(photo(), "image/png")])
    assert not service.storage.objects and not service.repository.rows


def test_photo_count_limit_is_enforced_before_upload(service):
    with pytest.raises(LandlordError, match="最多 20 張"):
        service.save(7, form(), [(photo(), "image/png")] * 21)
    assert not service.storage.objects and not service.repository.rows


def test_repository_query_filters_authenticated_owner():
    sql = str(LandlordRepository(Mock())._owned_query(7).compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))
    assert "owner_user_id = 7" in sql
    assert "lateterm" not in sql


@pytest.mark.parametrize("number,expected", [
    ("0912-345-678", "0912345678"), ("(02) 2345-6789", "0223456789"),
    ("+886 912 345 678", "0912345678"), ("+886-2-2345-6789", "0223456789"),
])
def test_contact_phone_normalization(number, expected):
    assert form(contact_phone=number).contact_phone == expected


@pytest.mark.parametrize("number", ["12345678", "091234567", "+1-212-555-1234", "0912345678<script>"])
def test_invalid_contact_phone_rejected(number):
    with pytest.raises(ValidationError):
        form(contact_phone=number)


def test_contact_and_self_reported_living_data_can_be_edited_without_touching_other_text(service):
    payload = form()
    created = service.save(7, payload, [(photo(), "image/png")])
    row = service.repository.rows[created.house_id]
    row.house.texts.append(HouseText(house_id=row.house_id, category="transportation", sort_order=0, line_text="原有交通資料"))
    row.house.feature.nearest_mrt_distance_m = 600
    updated = service.save(7, form(
        request_key=payload.request_key, image_order=["existing:0"], contact_name="代理聯絡人",
        contact_phone="(02) 2345-6789", contact_role="agent", contact_hours="",
        living_amenities=["bus", "hospital", "bus"], living_notes="",
    ), [], row.house_id)
    assert updated.detail.form.contact_name == "代理聯絡人" and updated.detail.form.contact_role == "agent"
    assert updated.detail.form.contact_phone == "0223456789" and updated.detail.form.contact_hours == ""
    assert updated.detail.form.living_amenities == ["bus", "hospital"] and updated.detail.form.living_notes == ""
    assert any(item.category == "transportation" for item in row.house.texts)
    assert row.house.feature.nearest_mrt_distance_m == 600


def test_new_taipei_listing_builds_address_with_its_city(service):
    created = service.save(7, form(district="板橋區", address="文化路1號"), [(photo(), "image/png")])

    assert service.repository.rows[created.house_id].house.full_address == "新北市板橋區文化路1號"


def test_changing_address_clears_old_coordinates(service):
    payload = form()
    created = service.save(7, payload, [(photo(), "image/png")])
    house = service.repository.rows[created.house_id].house
    house.latitude, house.longitude, house.geocode_precision = 25.0, 121.5, "street"

    service.save(7, form(
        request_key=payload.request_key, address="新路2號", image_order=["existing:0"],
    ), [], created.house_id)

    assert (house.latitude, house.longitude, house.geocode_precision) == (None, None, None)


def test_nearby_transit_round_trip_edit_and_remove_preserve_existing_transport(service):
    stops = [{"type": "mrt", "station_name": " 大安站 "}, {"type": "bus", "station_name": "信義路四段站"},
             {"type": "train", "station_name": "台北車站"}]
    payload = form(nearby_transit=stops)
    created = service.save(7, payload, [(photo(), "image/png")])
    row = service.repository.rows[created.house_id]
    saved = [item for item in row.house.texts if item.category == LANDLORD_TRANSIT_CATEGORY]
    assert [item.sort_order for item in saved] == [0, 1, 2]
    assert [stop.model_dump() for stop in created.detail.form.nearby_transit] == [
        {**stop, "station_name": stop["station_name"].strip()} for stop in stops
    ]
    assert '"type":"mrt"' in saved[0].line_text and "大安站" in saved[0].line_text
    row.house.texts.append(HouseText(house_id=row.house_id, category="transportation", sort_order=0, line_text="原有交通資料"))
    edited = service.save(7, form(request_key=payload.request_key, image_order=["existing:0"],
                                 nearby_transit=[stops[2], {"type": "bus", "station_name": "新站名"}]), [], row.house_id)
    assert [stop.station_name for stop in edited.detail.form.nearby_transit] == ["台北車站", "新站名"]
    cleared = service.save(7, form(request_key=payload.request_key, image_order=["existing:0"], nearby_transit=[]), [], row.house_id)
    assert cleared.detail.form.nearby_transit == []
    assert not any(item.category == LANDLORD_TRANSIT_CATEGORY for item in row.house.texts)
    assert any(item.category == "transportation" and item.line_text == "原有交通資料" for item in row.house.texts)


def test_nearby_transit_api_accepts_valid_data_rejects_invalid_and_respects_ownership(client, service):
    payload = form(nearby_transit=[{"type": "bus", "station_name": "公車站"}])
    headers = {"Origin": "http://localhost:3000"}
    response = client.post("/api/landlord/listings", headers=headers, data={"payload": payload.model_dump_json()},
                           files=[("files", ("one.png", photo(), "image/png"))])
    assert response.status_code == 201
    house_id = response.json()["house_id"]
    assert client.get(f"/api/landlord/listings/{house_id}").json()["form"]["nearby_transit"] == [
        {"type": "bus", "station_name": "公車站"}
    ]
    invalid = payload.model_dump(mode="json")
    invalid["nearby_transit"][0]["station_name"] = " "
    assert client.put(f"/api/landlord/listings/{house_id}", headers={**headers, "If-Match": service.repository.rows[house_id].updated_at.isoformat()}, data={"payload": json.dumps(invalid)}).status_code == 422
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(user_id=8)
    assert client.get(f"/api/landlord/listings/{house_id}").status_code == 404
    assert client.put(f"/api/landlord/listings/{house_id}", headers={**headers, "If-Match": service.repository.rows[house_id].updated_at.isoformat()}, data={"payload": payload.model_dump_json()}).status_code == 404


@pytest.fixture
def client(service):
    app.dependency_overrides[get_landlord_service] = lambda: service
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(user_id=7)
    app.dependency_overrides[get_session] = lambda: pytest.fail("不得取得真實 DB session")
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def test_disabled_routes_stop_before_auth_or_storage(client, monkeypatch):
    monkeypatch.setattr(settings, "landlord_enabled", False)
    app.dependency_overrides[get_current_user] = lambda: pytest.fail("停用時不應查會員 DB")
    app.dependency_overrides[get_landlord_service] = lambda: pytest.fail("停用時不應建立儲存體")
    assert client.get("/api/landlord/config").json()["enabled"] is False
    for method, path in [("get", "/listings"), ("get", "/listings/100"), ("post", "/listings"),
                         ("put", "/listings/100"), ("post", "/listings/100/withdraw"), ("post", "/listings/100/publish"), ("get", "/listings/100/equipment-review"),
                         ("put", "/listings/100/equipment-review"), ("get", "/listings/100/environment-analysis")]:
        assert getattr(client, method)("/api/landlord" + path).status_code == 503


@pytest.mark.parametrize("enabled,environment_enabled", [(False, False), (True, False), (False, True), (True, True)])
def test_api_sends_saved_response_before_background_processing(client, service, monkeypatch, enabled, environment_enabled):
    import httpx
    from backend.routers import landlord
    events = []
    monkeypatch.setattr(settings, "landlord_environment_enabled", environment_enabled)
    monkeypatch.setattr(settings, "detection_enabled", enabled)
    service.uow.commit.side_effect = lambda: events.append("commit")
    def background(house_id, keys):
        assert "response" in events
        assert service.repository.rows[house_id].house.images
        assert keys == tuple(sorted(image.storage_key for image in service.repository.rows[house_id].house.images))
        events.append("background")
    task = Mock(side_effect=background)
    monkeypatch.setattr(landlord, "analyze_landlord_listing", task)
    async def observed_app(scope, receive, send):
        async def observed_send(message):
            if message["type"] == "http.response.body" and not message.get("more_body", False):
                events.append("response")
            await send(message)
        await app(scope, receive, observed_send)
    async def request():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=observed_app), base_url="http://testserver") as http:
            return await http.post("/api/landlord/listings", headers={"Origin": "http://localhost:3000"},
                                   data={"payload": form().model_dump_json()},
                                   files=[("files", ("one.png", photo(), "image/png"))])
    response = asyncio.run(request())
    assert response.status_code == 201 and response.json()["status"] == "unpublished"
    assert events == (["commit", "response", "background"] if (enabled or environment_enabled) else ["commit", "response"])
    assert task.call_count == int(enabled or environment_enabled)


def test_api_never_schedules_on_failed_commit_and_skips_text_or_cover_edits(client, service, monkeypatch):
    from backend.routers import landlord
    monkeypatch.setattr(settings, "detection_enabled", True)
    task = Mock()
    monkeypatch.setattr(landlord, "analyze_landlord_listing", task)
    payload = form(image_order=["new:0", "new:1"])
    headers = {"Origin": "http://localhost:3000"}
    service.uow.commit.side_effect = RuntimeError("mock commit failed")
    failed = client.post("/api/landlord/listings", headers=headers, data={"payload": payload.model_dump_json()},
                         files=[("files", ("one.png", photo(), "image/png")), ("files", ("two.png", photo(), "image/png"))])
    assert failed.status_code == 503
    task.assert_not_called()
    # 替身不具備實體 DB rollback，清除失敗的記憶體列再測試成功路徑。
    service.repository.rows.clear()
    service.uow.commit.side_effect = None
    created = client.post("/api/landlord/listings", headers=headers, data={"payload": payload.model_dump_json()},
                          files=[("files", ("one.png", photo(), "image/png")), ("files", ("two.png", photo(), "image/png"))])
    assert created.status_code == 201 and task.call_count == 1
    house_id = created.json()["house_id"]
    task.reset_mock()
    for order in [["existing:0", "existing:1"], ["existing:1", "existing:0"]]:
        edited = form(request_key=payload.request_key, title="文字修改", image_order=order)
        assert client.put(f"/api/landlord/listings/{house_id}", headers={**headers, "If-Match": service.repository.rows[house_id].updated_at.isoformat()}, data={"payload": edited.model_dump_json()}).status_code == 200
    task.assert_not_called()
    edited = form(request_key=payload.request_key, image_order=["existing:0"])
    assert client.put(f"/api/landlord/listings/{house_id}", headers={**headers, "If-Match": service.repository.rows[house_id].updated_at.isoformat()}, data={"payload": edited.model_dump_json()}).status_code == 200
    task.assert_called_once()


def test_saved_create_and_new_photos_launch_independent_yolo_environment(client, service, monkeypatch):
    from backend.services import landlord_detection_service as worker
    monkeypatch.setattr(settings, "detection_enabled", True)
    monkeypatch.setattr(settings, "landlord_detection_python", "/tmp/wow-yolo-intel-venv/bin/python")
    events = []
    service.uow.commit.side_effect = lambda: events.append("commit")
    def launch(*args, **kwargs):
        assert events[-1] == "commit"
        assert kwargs["env"]["DETECTION_DEFAULT_MODEL"] == "yolo26m"
        payload = json.loads(kwargs["input"])
        images = service.repository.rows[payload["house_id"]].house.images
        assert set(payload["expected_keys"]) == {image.storage_key for image in images}
        events.append("launch")
    runner = Mock(side_effect=launch)
    monkeypatch.setattr(worker.subprocess, "run", runner)
    headers = {"Origin": "http://localhost:3000"}
    payload = form()
    response = client.post("/api/landlord/listings", headers=headers,
        data={"payload": payload.model_dump_json()}, files=[("files", ("one.png", photo(), "image/png"))])
    assert response.status_code == 201
    house_id = response.json()["house_id"]
    edited = form(request_key=payload.request_key, image_order=["existing:0", "new:0"])
    response = client.put(f"/api/landlord/listings/{house_id}", headers={**headers, "If-Match": service.repository.rows[house_id].updated_at.isoformat()},
        data={"payload": edited.model_dump_json()}, files=[("files", ("two.png", photo(), "image/png"))])
    assert response.status_code == 200
    assert response.json()["analysis_status"] == "pending"
    assert response.json()["status"] == "unpublished"
    assert events == ["commit", "launch", "commit", "launch"]
    service.uow.commit.side_effect = RuntimeError("mock failed commit")
    assert client.put(f"/api/landlord/listings/{house_id}", headers={**headers, "If-Match": service.repository.rows[house_id].updated_at.isoformat()},
        data={"payload": edited.model_dump_json()}, files=[("files", ("three.png", photo(), "image/png"))]).status_code == 503
    assert runner.call_count == 2


def test_multipart_api_crud_uses_fake_services_only(client, service):
    headers = {"Origin": "http://localhost:3000"}
    payload = form()
    created = client.post("/api/landlord/listings", headers=headers, data={"payload": payload.model_dump_json()}, files=[("files", ("cover.png", photo(), "image/png"))])
    assert created.status_code == 201, created.text
    assert "contact_phone" not in created.text and "0912345678" not in created.text
    house_id = created.json()["house_id"]
    assert client.get("/api/landlord/listings").json()["items"][0]["house_id"] == house_id
    detail = client.get(f"/api/landlord/listings/{house_id}")
    assert detail.status_code == 200 and detail.json()["form"]["contact_phone"] == "0912345678"
    assert detail.headers["Cache-Control"] == "no-store"
    assert "contact_phone" not in client.get("/api/landlord/listings").text
    edit = form(request_key=payload.request_key, title="已編輯", image_order=["existing:0"])
    response = client.put(f"/api/landlord/listings/{house_id}", headers={**headers, "If-Match": service.repository.rows[house_id].updated_at.isoformat()}, data={"payload": edit.model_dump_json()})
    assert response.status_code == 200 and response.json()["form"]["title"] == "已編輯"
    assert "contact_phone" not in response.text
    withdrawn = client.post(f"/api/landlord/listings/{house_id}/withdraw", headers=headers)
    assert withdrawn.json()["status"] == "withdrawn" and "contact_phone" not in withdrawn.text
    assert client.get("/api/landlord/listings/999").status_code == 404
    assert all(row.house.is_active is False for row in service.repository.rows.values())
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(user_id=8)
    assert client.get(f"/api/landlord/listings/{house_id}").status_code == 404
    assert client.put(f"/api/landlord/listings/{house_id}", headers={**headers, "If-Match": service.repository.rows[house_id].updated_at.isoformat()}, data={"payload": edit.model_dump_json()}).status_code == 404


def test_unauthenticated_and_untrusted_requests_rejected(client):
    assert client.post("/api/landlord/listings", headers={"Origin": "https://untrusted.invalid"}).status_code == 403
    def not_logged_in():
        raise HTTPException(401, "請先登入")
    app.dependency_overrides[get_current_user] = not_logged_in
    assert client.get("/api/landlord/listings").status_code == 401
    assert client.post("/api/landlord/listings", headers={"Origin": "http://localhost:3000"}).status_code == 401


@pytest.mark.parametrize("analysis_status", ["pending", "done", "failed"])
def test_publication_is_independent_of_analysis_and_preserves_photos(service, analysis_status):
    payload = form()
    created = service.save(7, payload, [(photo(), "image/png")])
    row = service.repository.rows[created.house_id]
    row.analysis_status = analysis_status
    images = [(image.storage_key, image.sort_order) for image in row.house.images]
    for operation, status in [(service.publish, "published"), (service.publish, "published"),
                              (service.withdraw, "withdrawn"), (service.withdraw, "withdrawn"),
                              (service.publish, "published")]:
        result = operation(7, row.house_id)
        assert result.status == status
        assert result.analysis_status == analysis_status
        assert [(image.storage_key, image.sort_order) for image in row.house.images] == images
        assert row.house.is_active is (status == "published")
    assert row.house.delisted_at is None
    assert not service.storage.deleted
    edited = service.save(7, form(request_key=payload.request_key, title="編輯已上架物件",
                                  image_order=["existing:0"]), [], row.house_id)
    assert edited.detail.status == "published" and edited.detail.analysis_status == analysis_status
    assert edited.detection_snapshot is None
    changed = service.save(7, form(request_key=payload.request_key, image_order=["new:0"]),
                           [(photo(), "image/png")], row.house_id)
    assert changed.detail.status == "published" and changed.detail.analysis_status == "pending"


def test_publication_commit_failure_is_reported(service):
    created = service.save(7, form(), [(photo(), "image/png")])
    service.uow.commit.side_effect = RuntimeError("mock DB failure")
    with pytest.raises(LandlordError, match="刊登狀態更新失敗"):
        service.publish(7, created.house_id)
    service.uow.rollback.assert_called_once()
    assert not service.storage.deleted


def test_publication_api_permissions_and_no_background_task(client, service, monkeypatch):
    from backend.routers import landlord
    task = Mock()
    monkeypatch.setattr(landlord, "analyze_landlord_listing", task)
    created = service.save(7, form(), [(photo(), "image/png")])
    headers = {"Origin": "http://localhost:3000"}
    url = f"/api/landlord/listings/{created.house_id}"
    row = service.repository.rows[created.house_id]
    row.analysis_status = "failed"
    monkeypatch.setattr(settings, "detection_enabled", True)
    for action, status in [("publish", "published"), ("withdraw", "withdrawn"), ("publish", "published")]:
        response = client.post(f"{url}/{action}", headers=headers)
        assert response.status_code == 200
        assert response.json()["status"] == status
        assert response.json()["analysis_status"] == "failed"
        assert "contact_phone" not in response.json().get("form", {})
    task.assert_not_called()
    for action in ("publish", "withdraw"):
        assert client.post(f"{url}/{action}", headers={"Origin": "https://untrusted.invalid"}).status_code == 403
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(user_id=8)
    for action in ("publish", "withdraw"):
        assert client.post(f"{url}/{action}", headers=headers).status_code == 404
    app.dependency_overrides[get_current_user] = lambda: (_ for _ in ()).throw(HTTPException(401, "未登入"))
    for action in ("publish", "withdraw"):
        assert client.post(f"{url}/{action}", headers=headers).status_code == 401


@pytest.fixture
def review_row(service):
    payload = form(image_order=["new:0", "new:1"])
    result = service.save(7, payload, [(photo(), "image/png"), (photo(), "image/png")])
    row = service.repository.rows[result.house_id]
    row.analysis_status = "done"
    service.repository.detection_rows = [
        (SimpleNamespace(house_id=row.house_id, run_id="run-a", storage_key=image.storage_key,
                         status="done", detections=[{"label": "refrigerator", "conf": 0.9, "box": [0, 0, 8, 8]}]),
         {"refrigerator": 0.4}) for image in row.house.images
    ]
    row.house.facilities.append(HouseFacility(house_id=row.house_id, source="vision", sort_order=0, tag="冰箱"))
    service.uow.reset_mock()
    return row


def test_review_reads_one_complete_legacy_run_without_inference_or_writes(service, review_row):
    result = service.equipment_review(7, review_row.house_id)
    assert result.analysis_run_id == "run-a"
    assert result.detected_facilities == ["冰箱"]
    assert set(result.listing_facilities) == {"桌子", "椅子", "冰箱"}
    assert result.images[0].detections[0].confidence == 0.9
    assert result.review_status == "unconfirmed" and result.confirmed_facilities is None
    assert review_row.analysis_run_id is None  # GET 不回填資料。
    service.uow.commit.assert_not_called()
    assert len(service.storage.objects) == 2


def test_review_confirmation_is_separate_and_handles_empty_selection(service, review_row):
    from backend.schemas.landlord import EquipmentReviewForm
    original = [(f.source, f.sort_order, f.tag) for f in review_row.house.facilities]
    result = service.equipment_review(7, review_row.house_id)
    saved = service.save_equipment_review(7, review_row.house_id, EquipmentReviewForm(
        facilities=["浴缸", "浴缸", "冷氣"], snapshot=result.snapshot))
    assert saved.confirmed_facilities == ["浴缸", "冷氣"] and saved.review_status == "confirmed"
    assert saved.snapshot != result.snapshot
    assert [(f.source, f.sort_order, f.tag) for f in review_row.house.facilities] == original
    assert review_row.house.feature.has_air_conditioner is None
    assert review_row.status == "unpublished" and review_row.analysis_status == "done"
    assert all(d.detections[0]["label"] == "refrigerator" for d, _ in service.repository.detection_rows)
    empty = service.save_equipment_review(7, review_row.house_id, EquipmentReviewForm(facilities=[], snapshot=saved.snapshot))
    assert empty.confirmed_facilities == [] and empty.review_status == "confirmed"


@pytest.mark.parametrize("change", ["replace", "add", "remove", "listing", "new_result", "new_run", "threshold"])
def test_review_rejects_stale_versions_and_preserves_previous_confirmation(service, review_row, change):
    from backend.schemas.landlord import EquipmentReviewForm
    current = service.equipment_review(7, review_row.house_id)
    saved = service.save_equipment_review(7, review_row.house_id, EquipmentReviewForm(facilities=["床"], snapshot=current.snapshot))
    if change == "replace": review_row.house.images[0].storage_key = "landlord/100/replacement.jpg"
    elif change == "add": review_row.house.images.append(HouseImage(house_id=review_row.house_id, sort_order=2, media_type="photo", storage_key="landlord/100/new.jpg", url="unused"))
    elif change == "remove": review_row.house.images.pop()
    elif change == "listing": review_row.house.facilities.append(HouseFacility(house_id=review_row.house_id, source="listing", sort_order=10, tag="洗衣機"))
    elif change == "new_result": service.repository.detection_rows[0][0].detections = []
    elif change == "new_run": review_row.analysis_run_id = "new-run"
    else: service.repository.detection_rows[0][1]["refrigerator"] = 0.95
    assert service.equipment_review(7, review_row.house_id).review_status == "stale"
    with pytest.raises(LandlordError) as error:
        service.save_equipment_review(7, review_row.house_id, EquipmentReviewForm(facilities=["電視"], snapshot=saved.snapshot))
    assert error.value.status_code == 409
    assert review_row.confirmed_facilities == ["床"]


def test_review_ignores_photo_order_cover_and_text_changes(service, review_row):
    from backend.schemas.landlord import EquipmentReviewForm
    current = service.equipment_review(7, review_row.house_id)
    saved = service.save_equipment_review(7, review_row.house_id, EquipmentReviewForm(facilities=["床"], snapshot=current.snapshot))
    review_row.house.images.reverse()
    for index, image in enumerate(review_row.house.images): image.sort_order = index
    review_row.house.title = "新標題"
    review_row.house.description = "新描述"
    current = service.equipment_review(7, review_row.house_id)
    assert current.review_status == "confirmed" and current.snapshot == saved.snapshot


@pytest.mark.parametrize("status", ["pending", "failed"])
def test_review_allows_manual_confirmation_without_model_results(service, review_row, status):
    from backend.schemas.landlord import EquipmentReviewForm
    review_row.analysis_status = status
    service.repository.detection_rows = []
    current = service.equipment_review(7, review_row.house_id)
    saved = service.save_equipment_review(7, review_row.house_id, EquipmentReviewForm(facilities=["冷氣"], snapshot=current.snapshot))
    assert saved.review_status == "confirmed" and saved.analysis_status == status
    assert review_row.status == "unpublished"


def test_review_does_not_mix_runs_or_use_removed_photos(service, review_row):
    from copy import deepcopy
    first, second = service.repository.detection_rows
    second[0].run_id = "run-b"
    assert service.equipment_review(7, review_row.house_id).analysis_run_id is None
    assert service.equipment_review(7, review_row.house_id).detected_facilities == []
    second[0].run_id = "run-a"
    duplicate = deepcopy(service.repository.detection_rows)
    for d, _ in duplicate: d.run_id = "run-b"
    service.repository.detection_rows += duplicate
    assert service.equipment_review(7, review_row.house_id).analysis_run_id is None  # 兩個完整 run 不猜測。
    review_row.analysis_run_id = "run-a"
    assert service.equipment_review(7, review_row.house_id).analysis_run_id == "run-a"
    service.repository.detection_rows.append((SimpleNamespace(house_id=999, run_id="run-a", storage_key="other", status="done", detections=[]), None))
    assert len(service.equipment_review(7, review_row.house_id).images) == 2


def test_concurrent_review_save_cannot_overwrite_another_confirmation(service, review_row):
    from backend.schemas.landlord import EquipmentReviewForm
    snapshot = service.equipment_review(7, review_row.house_id).snapshot
    service.save_equipment_review(7, review_row.house_id, EquipmentReviewForm(facilities=["床"], snapshot=snapshot))
    with pytest.raises(LandlordError) as error:
        service.save_equipment_review(7, review_row.house_id, EquipmentReviewForm(facilities=["冷氣"], snapshot=snapshot))
    assert error.value.status_code == 409 and review_row.confirmed_facilities == ["床"]


def test_equipment_review_api_validation_ownership_csrf_and_no_inference(client, service, review_row, monkeypatch):
    from backend.routers import landlord
    task = Mock()
    monkeypatch.setattr(landlord, "analyze_landlord_listing", task)
    url = f"/api/landlord/listings/{review_row.house_id}/equipment-review"
    headers = {"Origin": "http://localhost:3000"}
    response = client.get(url)
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    payload = {"facilities": ["冷氣", "冷氣"], "snapshot": response.json()["snapshot"]}
    saved = client.put(url, headers=headers, json=payload)
    assert saved.status_code == 200 and saved.json()["confirmed_facilities"] == ["冷氣"]
    assert client.put(url, headers=headers, json=payload).status_code == 409
    for extra in [{"facilities": ["任意設備"]}, {"owner_user_id": 8}, {"snapshot": "bad"}]:
        assert client.put(url, headers=headers, json={**payload, **extra}).status_code == 422
    assert client.put(url, headers={"Origin": "https://untrusted.invalid"}, json=payload).status_code == 403
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(user_id=8)
    assert client.get(url).status_code == 404
    assert client.put(url, headers=headers, json=payload).status_code == 404
    app.dependency_overrides[get_current_user] = lambda: (_ for _ in ()).throw(HTTPException(401, "未登入"))
    assert client.get(url).status_code == 401
    assert client.put(url, headers=headers, json=payload).status_code == 401
    task.assert_not_called()


def test_review_database_commit_failure_is_reported(service, review_row):
    from backend.schemas.landlord import EquipmentReviewForm
    current = service.equipment_review(7, review_row.house_id)
    service.uow.commit.side_effect = RuntimeError("mock unavailable")
    with pytest.raises(LandlordError, match="設備確認儲存失敗"):
        service.save_equipment_review(7, review_row.house_id, EquipmentReviewForm(facilities=[], snapshot=current.snapshot))
    service.uow.rollback.assert_called_once()


def test_actual_photo_save_invalidates_confirmation_without_erasing_it(service, review_row):
    from backend.schemas.landlord import EquipmentReviewForm
    current = service.equipment_review(7, review_row.house_id)
    service.save_equipment_review(7, review_row.house_id, EquipmentReviewForm(facilities=["床"], snapshot=current.snapshot))
    service.save(7, form(request_key=review_row.request_key, image_order=["new:0"]), [(photo(), "image/png")], review_row.house_id)
    result = service.equipment_review(7, review_row.house_id)
    assert result.review_status == "stale" and result.confirmed_facilities == ["床"]
    assert review_row.analysis_run_id is None and review_row.analysis_status == "pending"


def test_later_analysis_keeps_manual_confirmation_but_requires_recheck(service, review_row):
    from backend.schemas.landlord import EquipmentReviewForm
    review_row.analysis_status = "failed"
    review = service.equipment_review(7, review_row.house_id)
    service.save_equipment_review(7, review_row.house_id, EquipmentReviewForm(facilities=["浴缸"], snapshot=review.snapshot))
    review_row.analysis_status = "done"
    review_row.analysis_run_id = "run-a"
    current = service.equipment_review(7, review_row.house_id)
    assert current.review_status == "stale" and current.confirmed_facilities == ["浴缸"]
    assert current.detected_facilities == ["冰箱"]
    assert review_row.status == "unpublished"


def test_real_cover_only_save_keeps_confirmation_and_run_reference(service, review_row):
    from backend.schemas.landlord import EquipmentReviewForm
    review_row.analysis_run_id = "run-a"
    before = service.equipment_review(7, review_row.house_id)
    saved = service.save_equipment_review(7, review_row.house_id, EquipmentReviewForm(facilities=["床"], snapshot=before.snapshot))
    saved_cover = service.save(7, form(request_key=review_row.request_key, image_order=["existing:1", "existing:0"]), [], review_row.house_id)
    after = service.equipment_review(7, review_row.house_id)
    assert after.review_status == "confirmed" and after.snapshot == saved.snapshot
    assert review_row.analysis_run_id == "run-a" and saved_cover.detection_snapshot is None


def test_review_reports_incomplete_explicit_run_without_using_another_run(service, review_row):
    review_row.analysis_run_id = "missing-run"
    result = service.equipment_review(7, review_row.house_id)
    assert result.message and "不完整" in result.message
    assert result.detected_facilities == []
    assert all(image.status == "pending" for image in result.images)


def test_twenty_photos_and_incremental_edit_use_same_limit(service):
    first = service.save(7, form(image_order=[f"new:{i}" for i in range(15)]), [(photo(), "image/png")] * 15)
    row = service.repository.rows[first.house_id]
    updated = form(request_key=row.request_key,
                   image_order=[f"existing:{i}" for i in range(15)] + [f"new:{i}" for i in range(5)])
    result = service.save(7, updated, [(photo(), "image/png")] * 5, house_id=first.house_id)
    assert len(result.detail.images) == 20
    stored = len(service.storage.objects)
    with pytest.raises(ValidationError):
        form(image_order=[f"existing:{i}" for i in range(20)] + ["new:0"])
    assert len(service.storage.objects) == stored


def test_environment_api_is_owner_only_readonly_and_disabled_does_not_read_new_column(client, service, monkeypatch):
    from backend.services import landlord_environment_service as environment
    monkeypatch.setattr(settings, "landlord_environment_enabled", False)
    result = service.save(7, form(), [(photo(), "image/png")])
    loader = Mock(side_effect=AssertionError("停用時不得依賴新 migration"))
    monkeypatch.setattr(LandlordRepository, "environment_data", loader)
    commits = service.uow.commit.call_count
    response = client.get(f"/api/landlord/listings/{result.house_id}/environment-analysis")
    assert response.status_code == 200 and response.json()["enabled"] is False
    assert response.headers["Cache-Control"] == "no-store"
    assert service.uow.commit.call_count == commits
    loader.assert_not_called()
    assert client.get("/api/landlord/listings/999/environment-analysis").status_code == 404
    service.repository.rows[result.house_id].owner_user_id = 8
    assert client.get(f"/api/landlord/listings/{result.house_id}/environment-analysis").status_code == 404


def test_environment_api_reads_saved_results_and_hides_stale_photos(client, service, monkeypatch):
    from backend.services import landlord_environment_service as environment
    monkeypatch.setattr(settings, "landlord_environment_enabled", True)
    result = service.save(7, form(), [(photo(), "image/png")])
    row = service.repository.rows[result.house_id]
    key = row.house.images[0].storage_key
    saved = {"fingerprint": environment.fingerprint([key]), "renovation": {"status": "done", "tier": "premium", "p_premium": .8},
             "bathroom": {"status": "done", "evidence": [{"storage_key": key, "label": "dry_wet_separation", "confidence": .7}]}}
    monkeypatch.setattr(LandlordRepository, "environment_data", lambda *args: saved)
    path = f"/api/landlord/listings/{result.house_id}/environment-analysis"
    commits = service.uow.commit.call_count
    response = client.get(path)
    assert response.json()["renovation"]["tier"] == "premium"
    assert response.json()["bathroom"]["confirmed"] is True
    assert len(response.json()["bathroom"]["evidence"]) == 1
    row.house.images[0].storage_key = "landlord/new"
    assert client.get(path).json()["renovation"]["tier"] is None
    assert client.get(path).json()["bathroom"]["evidence"] == []
    assert service.uow.commit.call_count == commits


@pytest.mark.parametrize("failure,status", [("rejected", 422), ("unavailable", 503)])
@pytest.mark.parametrize("operation", ["create", "edit", "append"])
def test_photo_review_blocks_all_storage_and_background_tasks(client, service, monkeypatch, failure, status, operation):
    from backend.services import landlord_photo_service as module
    from backend.services.landlord_nsfw_service import PhotoRejected, SafetyUnavailable
    from backend.routers import landlord
    original = form()
    house_id = None
    if operation != "create":
        house_id = service.save(7, original, [(photo(), "image/png")]).house_id
    stored = dict(service.storage.objects)
    commits = service.uow.commit.call_count
    task = Mock()
    monkeypatch.setattr(landlord, "analyze_landlord_listing", task)
    monkeypatch.setattr(settings, "detection_enabled", True)
    error = PhotoRejected(1) if failure == "rejected" else SafetyUnavailable("unavailable")
    reviewer = Mock(side_effect=error)
    monkeypatch.setattr(module, "review_uploads", reviewer)
    order = (["existing:0"] if operation == "append" else []) + ["new:0", "new:1"]
    payload = form(request_key=original.request_key, image_order=order)
    path = "/api/landlord/listings" + (f"/{house_id}" if house_id else "")
    response = (client.put if house_id else client.post)(path, headers={"Origin": "http://localhost:3000", **({"If-Match": service.repository.rows[house_id].updated_at.isoformat()} if house_id else {})},
        data={"payload": payload.model_dump_json()}, files=[("files", ("one.png", photo(), "image/png")), ("files", ("two.png", photo(), "image/png"))])
    assert response.status_code == status
    assert "本次照片均未儲存" in response.json()["detail"]
    if failure == "rejected": assert f"第 {3 if operation == 'append' else 2} 張" in response.json()["detail"]
    assert len(reviewer.call_args.args[0]) == 2
    assert service.storage.objects == stored and not service.storage.deleted
    assert service.uow.commit.call_count == commits
    assert len(service.repository.rows) == int(house_id is not None)
    if house_id: assert len(service.repository.rows[house_id].house.images) == 1
    task.assert_not_called()


def test_accepted_photos_are_reviewed_before_any_storage_and_saving(client, service, monkeypatch):
    from backend.services import landlord_photo_service as module
    events = []
    original_put = service.storage.put
    def review(uploads):
        assert not service.repository.rows and not service.storage.objects
        events.append("review")
    def put(*args):
        assert events == ["review"]
        events.append("put"); original_put(*args)
    monkeypatch.setattr(module, "review_uploads", review)
    monkeypatch.setattr(service.storage, "put", put)
    response = client.post("/api/landlord/listings", headers={"Origin": "http://localhost:3000"},
        data={"payload": form().model_dump_json()}, files=[("files", ("one.png", photo(), "image/png"))])
    assert response.status_code == 201 and events == ["review", "put"]


@pytest.mark.parametrize("phase", ["before_save", "after_review", "after_upload", "before_commit"])
def test_interrupted_save_never_commits_and_cleans_only_new_images(service, monkeypatch, phase):
    from backend.services import landlord_photo_service as module
    stopped = False
    def check():
        if stopped:
            raise LandlordError("request interrupted", 408)
    if phase == "before_save":
        stopped = True
    if phase == "after_review":
        def review(_):
            nonlocal stopped
            stopped = True
        monkeypatch.setattr(module, "review_uploads", review)
    if phase == "after_upload":
        put = service.storage.put
        def upload(*args):
            nonlocal stopped
            put(*args); stopped = True
        monkeypatch.setattr(service.storage, "put", upload)
    if phase == "before_commit":
        detail = service.detail
        def result(row):
            nonlocal stopped
            value = detail(row); stopped = True
            return value
        monkeypatch.setattr(service, "detail", result)
    with pytest.raises(LandlordError) as caught:
        service.save(7, form(), [(photo(), "image/png")], check_request=check)
    assert caught.value.status_code == 408
    service.uow.commit.assert_not_called()
    service.uow.rollback.assert_called_once()
    assert not service.storage.objects


def test_retry_and_concurrent_save_do_not_upload_again(client, service, monkeypatch):
    from backend.routers import landlord
    payload = form()
    body = {"payload": payload.model_dump_json()}
    files = [("files", ("one.png", photo(), "image/png"))]
    headers = {"Origin": "http://localhost:3000"}
    first = client.post("/api/landlord/listings", headers=headers, data=body, files=files)
    assert first.status_code == 201
    stored = dict(service.storage.objects)
    retry = client.post("/api/landlord/listings", headers=headers, data=body, files=files)
    assert retry.json()["house_id"] == first.json()["house_id"]
    assert len(service.repository.rows) == 1 and service.storage.objects == stored
    # 模擬前一個請求仍持有交易鎖：任何照片審核／寫入之前即停止。
    monkeypatch.setattr(service.repository, "begin_landlord_save", lambda *_: False)
    monkeypatch.setattr(landlord, "analyze_landlord_listing", Mock())
    result = client.post("/api/landlord/listings", headers=headers, data=body, files=files)
    assert result.status_code == 409 and service.storage.objects == stored
    landlord.analyze_landlord_listing.assert_not_called()


def test_edit_retry_requires_current_version_before_review_or_upload(client, service, monkeypatch):
    from backend.services import landlord_photo_service as module
    payload = form()
    result = service.save(7, payload, [(photo(), "image/png")])
    path = f"/api/landlord/listings/{result.house_id}"
    version = client.get(path).json()["updated_at"]
    edit = form(request_key=payload.request_key, image_order=["existing:0", "new:0"])
    headers = {"Origin": "http://localhost:3000"}
    body = {"payload": edit.model_dump_json()}
    files = [("files", ("two.png", photo(), "image/png"))]
    assert client.put(path, headers=headers, data=body, files=files).status_code == 428
    headers["If-Match"] = f'"{version}"'
    assert client.put(path, headers=headers, data=body, files=files).status_code == 200
    stored = dict(service.storage.objects)
    reviewer = Mock(side_effect=AssertionError("stale retry must not review"))
    monkeypatch.setattr(module, "review_uploads", reviewer)
    assert client.put(path, headers=headers, data=body, files=files).status_code == 409
    assert service.storage.objects == stored
    reviewer.assert_not_called()


def test_disconnect_during_review_stops_storage_and_keeps_session_until_worker_finishes(service, monkeypatch):
    import asyncio
    from threading import Event
    from backend.routers import landlord
    from backend.services import landlord_photo_service as module
    stop = Event()
    request = SimpleNamespace(headers={}, disconnected=False)
    async def is_disconnected(): return request.disconnected
    request.is_disconnected = is_disconnected
    async def parse(_): return form(), [(photo(), "image/png")]
    monkeypatch.setattr(landlord, "Event", lambda: stop)
    monkeypatch.setattr(landlord, "parse_form", parse)
    def review(_):
        request.disconnected = True
        assert stop.wait(3), "disconnect watcher did not signal worker"
    monkeypatch.setattr(module, "review_uploads", review)
    with pytest.raises(LandlordError) as caught:
        asyncio.run(landlord.save_request(request, service, 7))
    assert caught.value.status_code == 408
    assert not service.storage.objects
    service.uow.commit.assert_not_called()
    service.uow.rollback.assert_called_once()


def test_save_deadline_expires_before_writes(service, monkeypatch):
    import asyncio
    from backend.routers import landlord
    async def parse(_): return form(), [(photo(), "image/png")]
    async def connected(): return False
    monkeypatch.setattr(landlord, "parse_form", parse)
    monkeypatch.setattr(landlord, "SAVE_TIMEOUT_SECONDS", -1)
    request = SimpleNamespace(headers={}, is_disconnected=connected)
    with pytest.raises(LandlordError) as caught:
        asyncio.run(landlord.save_request(request, service, 7))
    assert caught.value.status_code == 408
    assert not service.storage.objects
    service.uow.commit.assert_not_called()


def test_cancelled_http_task_waits_for_storage_worker_to_rollback(service, monkeypatch):
    import asyncio
    from threading import Event
    from backend.routers import landlord
    from backend.services import landlord_photo_service as module
    entered, release = Event(), Event()
    async def parse(_): return form(), [(photo(), "image/png")]
    async def connected(): return False
    monkeypatch.setattr(landlord, "parse_form", parse)
    def review(_):
        entered.set()
        assert release.wait(3)
    monkeypatch.setattr(module, "review_uploads", review)
    async def run():
        task = asyncio.create_task(landlord.save_request(SimpleNamespace(headers={}, is_disconnected=connected), service, 7))
        assert await asyncio.to_thread(entered.wait, 3)
        task.cancel()
        await asyncio.sleep(0)  # 讓 route 設定停止旗標，但不可提早釋放 session。
        assert not task.done()
        release.set()
        with pytest.raises(asyncio.CancelledError): await task
    asyncio.run(run())
    assert not service.storage.objects
    service.uow.rollback.assert_called_once()
    service.uow.commit.assert_not_called()


def test_landlord_request_lock_is_stable_scoped_and_transaction_local(service):
    repository = service.repository
    repository.session.scalar.return_value = True
    key = uuid4()
    assert repository.begin_landlord_save(7, key)
    first = repository.session.scalar.call_args.args[1]["key"]
    assert repository.begin_landlord_save(7, key)
    assert repository.session.scalar.call_args.args[1]["key"] == first
    assert repository.begin_landlord_save(8, key)
    assert repository.session.scalar.call_args.args[1]["key"] != first
    assert "pg_try_advisory_xact_lock" in str(repository.session.scalar.call_args.args[0])
    assert all(str(call.args[0]).startswith("SET LOCAL") for call in repository.session.execute.call_args_list)


@pytest.mark.parametrize("city,district", [("臺北市", "大安區"), ("新北市", "板橋區"), ("新北市", "烏來區")])
def test_landlord_city_and_optional_fields_roundtrip(client, service, city, district):
    payload = form(city=city, district=district, total_floor=None, description="",
                   rent_includes=["水費", "管理費", "網路"], management_fee=0, publish_contact=True)
    response = client.post("/api/landlord/listings", headers={"Origin": "http://localhost:3000"},
        data={"payload": payload.model_dump_json()}, files=[("files", ("photo.png", photo(), "image/png"))])
    assert response.status_code == 201, response.text
    house_id = response.json()["house_id"]
    path = f"/api/landlord/listings/{house_id}"
    data = client.get(path).json()
    assert data["form"]["city"] == ("台北市" if city == "臺北市" else city)
    assert data["form"]["district"] == district
    assert data["form"]["total_floor"] is None and data["form"]["description"] == ""
    assert data["form"]["rent_includes"] == ["水費", "管理費", "網路"]
    assert data["form"]["publish_contact"] is True
    row = service.repository.rows[house_id]
    assert row.house.floor_text == "3F" and row.house.feature.floor_ratio is None
    assert row.house.full_address.startswith(f"{payload.city}{district}")
    updated = form(request_key=payload.request_key, city=city, district=district, total_floor=None, description="",
                   management_fee=500, rent_includes=["電費"], water_fee_method="台水繳費", image_order=["existing:0"])
    saved = client.put(path, headers={"Origin": "http://localhost:3000", "If-Match": data["updated_at"]},
                       data={"payload": updated.model_dump_json()})
    assert saved.status_code == 200, saved.text
    again = client.get(path).json()["form"]
    assert again["management_fee"] == 500 and again["rent_includes"] == ["電費"]
    assert again["water_fee_method"] == "台水繳費" and again["publish_contact"] is False
    assert len([item for item in row.house.texts if item.category == "landlord_terms"]) == 1


@pytest.mark.parametrize("changes", [
    {"city": "新北市", "district": "大安區"}, {"city": "台北市", "district": "板橋區"},
    {"rent_includes": ["無", "水費"]}, {"rent_includes": ["未知費用"]},
    {"rent_includes": ["管理費"], "management_fee": 100},
    {"rent_includes": ["水費"], "water_fee_method": "費用另計"},
])
def test_landlord_rejects_inconsistent_city_or_fees(changes):
    with pytest.raises(ValidationError): form(**changes)


def test_landlord_none_fee_and_old_form_have_safe_defaults(service):
    payload = form(rent_includes=["無"], total_floor=None, description="")
    assert payload.rent_includes == ["無"]
    saved = service.save(7, payload, [(photo(), "image/png")])
    row = service.repository.rows[saved.house_id]
    row.house.texts = [item for item in row.house.texts if item.category != "landlord_terms"]
    old = service.get(7, row.house_id).form
    assert old.rent_includes == ["無"] and old.water_fee_method is None and old.publish_contact is False


@pytest.mark.parametrize("included,water,electricity", [
    (["無"], "台水繳費", "台電繳費"),
    (["水費"], None, "平分帳單"),
    (["水費", "電費", "管理費"], None, None),
])
def test_fee_methods_roundtrip(client, included, water, electricity):
    payload = form(rent_includes=included, water_fee_method=water,
                   electricity_fee_method=electricity, management_fee=0)
    created = client.post("/api/landlord/listings", headers={"Origin": "http://localhost:3000"},
        data={"payload": payload.model_dump_json()}, files=[("files", ("photo.png", photo(), "image/png"))])
    assert created.status_code == 201, created.text
    detail = client.get(f"/api/landlord/listings/{created.json()['house_id']}").json()["form"]
    assert detail["rent_includes"] == included
    assert detail["water_fee_method"] == water
    assert detail["electricity_fee_method"] == electricity


@pytest.mark.parametrize("changes", [
    {"rent_includes": []},
    {"rent_includes": ["電費"], "electricity_fee_method": "費用另計"},
    {"electricity_fee_method": "不明方式"},
])
def test_reject_missing_or_conflicting_fee_choices(changes):
    with pytest.raises(ValidationError): form(**changes)
