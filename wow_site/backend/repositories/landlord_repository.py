from datetime import datetime, timezone
import hashlib
import json

from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session, selectinload

from backend.models.house import (
    House,
    HouseFacility,
    HouseFeature,
    HouseImage,
    HouseText,
    LandlordListing,
)
from backend.schemas.landlord import (
    LANDLORD_LIVING_CATEGORY, LANDLORD_LIVING_NOTES_CATEGORY, LANDLORD_TRANSIT_CATEGORY,
    LISTING_FACILITIES, LIVING_AMENITIES, LandlordForm, LandlordTerms, LANDLORD_TERMS_CATEGORY,
)
from backend.schemas.search import city_of


class LandlordRepository:
    """`wow` schema 的房東房源查詢。

    僅使用 `select` / `join` / `where` 等可攜建構，不寫死資料庫方言。
    """

    def __init__(self, session: Session) -> None:
        self.session = session

    def _owned_query(self, owner_user_id: int):
        return select(LandlordListing).where(
            LandlordListing.owner_user_id == owner_user_id,
        ).options(
            selectinload(LandlordListing.house).selectinload(House.feature),
            selectinload(LandlordListing.house).selectinload(House.images),
            selectinload(LandlordListing.house).selectinload(House.facilities),
            selectinload(LandlordListing.house).selectinload(House.texts),
        )

    def owned_listings(self, owner_user_id: int) -> list[LandlordListing]:
        return list(self.session.scalars(self._owned_query(owner_user_id).order_by(
            LandlordListing.updated_at.desc(), LandlordListing.house_id.desc(),
        )))

    def owned_listing(self, owner_user_id: int, house_id: int, *, lock: bool = False):
        stmt = self._owned_query(owner_user_id).where(LandlordListing.house_id == house_id)
        if lock:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        return self.session.scalar(stmt)

    def owned_request(self, owner_user_id: int, request_key):
        return self.session.scalar(self._owned_query(owner_user_id).where(
            LandlordListing.request_key == request_key,
        ))

    def begin_landlord_save(self, owner_user_id: int, request_key) -> bool:
        # 僅限這筆交易；避免資料庫等待拖過 HTTP 預算，不改共用服務設定。
        self.session.execute(text("SET LOCAL statement_timeout = '10s'"))
        self.session.execute(text("SET LOCAL lock_timeout = '2s'"))
        # 同一新增請求尚無 row 可鎖；交易鎖讓重試在任何圖片寫入前停止。
        key = int.from_bytes(hashlib.sha256(f"landlord:{owner_user_id}:{request_key}".encode()).digest()[:8], "big", signed=True)
        return bool(self.session.scalar(text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": key}))

    def new_landlord_listing(self, owner_user_id: int, form: LandlordForm):
        # 只使用本站 house 的 identity sequence，不寫入或借用來源資料表。
        house_id = self.session.scalar(text("SELECT nextval(pg_get_serial_sequence('wow.house', 'id'))"))
        house = House(id=house_id, source="landlord", source_listing_id=house_id, is_active=False)
        house.feature = HouseFeature(house_id=house_id)
        row = LandlordListing(
            house_id=house_id, owner_user_id=owner_user_id, house=house,
            request_key=form.request_key, status="unpublished", analysis_status="pending",
        )
        self.session.add(row)
        return row

    def update_landlord_fields(self, row: LandlordListing, form: LandlordForm):
        house, feature = row.house, row.house.feature
        now = datetime.now(timezone.utc)
        house.title, house.kind, house.rent = form.title, form.kind, form.rent
        full_address = f"{city_of(form.district)}{form.district}{form.address}"
        if house.full_address != full_address:
            # 地址換了就讓舊座標失效，下次每日同步重新定位。
            house.latitude = house.longitude = house.geocode_precision = None
        house.full_address = full_address
        house.pattern_text = f"{form.bedrooms}房{form.living_rooms}廳{form.bathrooms}衛"
        house.sqm_text = f"{form.area_ping:g}坪"
        house.floor_text = f"{form.floor}F" + (f"/{form.total_floor}F" if form.total_floor is not None else "")
        house.pet_text = "可養寵物" if form.pet_allowed else "不可養寵物"
        house.cook_text = "可開伙" if form.cooking_allowed else "不可開伙"
        house.rental_period = f"最短租期{form.rental_period_months}個月"
        house.description = form.description
        if house.upload_date is None:
            house.upload_date, house.upload_text = now.date(), now.date().isoformat()
        house.updated_at = now
        for key in ("district", "bedrooms", "living_rooms", "bathrooms", "area_ping", "balcony_count",
                    "cooking_allowed", "pet_allowed", "rental_period_months"):
            setattr(feature, key, getattr(form, key))
        feature.current_floor_start = feature.current_floor_end = form.floor
        feature.total_floor = form.total_floor
        # 沿用 ingest.parse_pattern 的分類名稱，依房型選定，保留表單的房廳衛數值。
        feature.layout_type = {1: "standard", 2: "suite", 3: "shared_suite", 4: "shared_room"}[form.kind]
        feature.floor_type = "single"
        feature.floor_ratio = round(form.floor / form.total_floor, 3) if form.total_floor is not None else None
        feature.is_basement = feature.is_rooftop_addition = feature.is_whole_building = False
        feature.rent_per_ping = form.rent / form.area_ping
        feature.has_balcony = form.balcony_count > 0
        feature.has_elevator = True if form.has_elevator else None
        for key in LISTING_FACILITIES:
            if key.startswith("has_"):
                # 未勾選只代表未提供正向資訊，不表示確認沒有。
                setattr(feature, key, True if key in form.facilities else None)
        feature.has_table = True if {"table", "chair"}.issubset(form.facilities) else None
        row.deposit, row.management_fee = form.deposit, form.management_fee
        row.rental_subsidy, row.additional_notes = form.rental_subsidy, form.additional_notes
        for key in ("contact_name", "contact_phone", "contact_role", "contact_hours"):
            setattr(row, key, getattr(form, key))
        row.updated_at = now
        # 刊登條件與模型分析結果分開，沿用既有 house_text 的 JSON 保存方式。
        self.session.execute(delete(HouseText).where(
            HouseText.house_id == house.id, HouseText.category == LANDLORD_TERMS_CATEGORY,
        ))
        self.session.add_all([HouseText(
            house_id=house.id, category=LANDLORD_TERMS_CATEGORY, sort_order=0,
            line_text=LandlordTerms(**{key: getattr(form, key) for key in LandlordTerms.model_fields}).model_dump_json(),
        )])
        self.session.flush()
        self.session.execute(delete(HouseFacility).where(
            HouseFacility.house_id == house.id, HouseFacility.source == "listing",
        ))
        tags = [LISTING_FACILITIES[key] for key in form.facilities]
        if form.has_elevator:
            tags.append("電梯")
        if feature.has_table:
            tags.append("桌椅")
        if feature.has_balcony:
            tags.append(f"{form.balcony_count}陽台")
        self.session.add_all([
            HouseFacility(house_id=house.id, source="listing", sort_order=index, tag=tag)
            for index, tag in enumerate(tags)
        ])
        self.session.flush()
        self.session.expire(house, ["facilities"])
        # 只更新房東自填分類，不碰原有交通、學區與距離資料。
        self.session.execute(delete(HouseText).where(
            HouseText.house_id == house.id,
            HouseText.category.in_([LANDLORD_LIVING_CATEGORY, LANDLORD_LIVING_NOTES_CATEGORY, LANDLORD_TRANSIT_CATEGORY]),
        ))
        self.session.add_all([
            HouseText(house_id=house.id, category=LANDLORD_LIVING_CATEGORY,
                      sort_order=index, line_text=LIVING_AMENITIES[key])
            for index, key in enumerate(form.living_amenities)
        ])
        if form.living_notes:
            self.session.add(HouseText(house_id=house.id, category=LANDLORD_LIVING_NOTES_CATEGORY,
                                      sort_order=0, line_text=form.living_notes))
        # 每列保存一個自填站點；JSON 保留交通類型，sort_order 保留跨類型順序。
        self.session.add_all([
            HouseText(house_id=house.id, category=LANDLORD_TRANSIT_CATEGORY,
                      sort_order=index, line_text=stop.model_dump_json())
            for index, stop in enumerate(form.nearby_transit)
        ])
        self.session.flush()
        self.session.expire(house, ["texts"])

    def replace_landlord_images(self, row: LandlordListing, images: list[dict]):
        self.session.execute(delete(HouseImage).where(HouseImage.house_id == row.house_id))
        self.session.add_all([
            HouseImage(house_id=row.house_id, sort_order=index, media_type="photo", **image)
            for index, image in enumerate(images)
        ])
        self.session.flush()
        self.session.expire(row.house, ["images"])

    def clear_landlord_vision(self, row: LandlordListing):
        self.session.execute(delete(HouseFacility).where(
            HouseFacility.house_id == row.house_id, HouseFacility.source == "vision",
        ))
        self.session.expire(row.house, ["facilities"])

    def publish_landlord_listing(self, row: LandlordListing):
        row.status = "published"
        row.updated_at = datetime.now(timezone.utc)
        row.house.is_active = True
        row.house.delisted_at = None

    def withdraw_landlord_listing(self, row: LandlordListing):
        row.status = "withdrawn"
        row.updated_at = datetime.now(timezone.utc)
        row.house.is_active, row.house.delisted_at = False, row.updated_at

    # ---- 環境分析（居住環境） ----

    def environment_data(self, house_id: int) -> dict:
        """讀取 `landlord_listing.environment_analysis`。

        刻意保留 `text()`：migration 前不能讓 ORM 的 INSERT/RETURNING 依賴
        這個新欄位，因此 `LandlordListing` 不新增對應屬性。
        """
        value = self.session.execute(
            text("SELECT environment_analysis FROM wow.landlord_listing WHERE house_id=:id"),
            {"id": house_id},
        ).scalar_one()
        return value or {}

    def save_environment_data(self, house_id: int, data: dict) -> None:
        self.session.execute(
            text("UPDATE wow.landlord_listing SET environment_analysis=CAST(:data AS jsonb) WHERE house_id=:id"),
            {"id": house_id, "data": json.dumps(data, allow_nan=False)},
        )

    def locked_landlord_photos(self, house_id: int, keys):
        """鎖住房東房源並回傳目前照片；與 `keys` 不符時視為已過期。"""
        row = self.session.scalar(select(LandlordListing).join(
            House, House.id == LandlordListing.house_id,
        ).where(
            LandlordListing.house_id == house_id, House.source == "landlord",
        ).with_for_update(of=LandlordListing))
        if row is None:
            return None, []
        images = self.session.execute(select(HouseImage.sort_order, HouseImage.storage_key).where(
            HouseImage.house_id == house_id, HouseImage.media_type == "photo",
        ).order_by(HouseImage.sort_order)).all()
        return (row, images) if {key for _, key in images} == set(keys) else (None, [])
