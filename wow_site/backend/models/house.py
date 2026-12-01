"""`wow` schema 的 ORM 模型。

結構與欄位說明見 `docs/db/wow-site-db.md`；建表語句見
`alembic/versions/20261018_01_create_wow_schema.py`。

所有模型都落在 `wow` schema——由 `backend/db/base.py` 的
`MetaData(schema="wow")` 統一綁定，此處不需逐一標註。
"""

from __future__ import annotations

import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Double,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    PrimaryKeyConstraint,
    REAL,
    SmallInteger,
    Text,
    UniqueConstraint,
    Uuid,
    desc,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.persistence.db.base import Base
from backend.persistence.db.types import GeographyPoint

# 設備旗標欄位（`house_feature` 與 `lateterm.ml_listing_features` 同名）。
FACILITY_FLAGS = (
    "has_refrigerator",
    "has_washing_machine",
    "has_tv",
    "has_air_conditioner",
    "has_water_heater",
    "has_bed",
    "has_wardrobe",
    "has_cable",
    "has_internet",
    "has_gas",
    "has_sofa",
    "has_table",
    "has_balcony",
    "has_elevator",
    "has_parking",
)


class HouseKind(Base):
    """房源類別字典（代碼沿用 591 爬蟲）。"""

    __tablename__ = "house_kind"

    code: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)


class House(Base):
    """房源主體：網站正式資料，也是對外的房源 ID 來源。"""

    __tablename__ = "house"
    __table_args__ = (
        UniqueConstraint("source", "source_listing_id", name="uq_house_source"),
        CheckConstraint("rent >= 0", name="ck_house_rent_non_negative"),
        ForeignKeyConstraint(["kind"], ["wow.house_kind.code"], name="fk_house_kind"),
        Index(
            "idx_house_active_newest",
            desc("upload_date"),
            "id",
            postgresql_where=text("is_active"),
        ),
        Index("idx_house_active_rent", "rent", "id", postgresql_where=text("is_active")),
        Index("idx_house_kind", "kind"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=False), primary_key=True)
    source: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'591'")
    )
    source_listing_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    delisted_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True))

    title: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    rent: Mapped[int] = mapped_column(Integer, nullable=False)
    pattern_text: Mapped[str] = mapped_column(Text, nullable=False)
    sqm_text: Mapped[str] = mapped_column(Text, nullable=False)
    floor_text: Mapped[str] = mapped_column(Text, nullable=False)
    full_address: Mapped[str] = mapped_column(Text, nullable=False)
    pet_text: Mapped[str] = mapped_column(Text, nullable=False)
    cook_text: Mapped[str] = mapped_column(Text, nullable=False)
    rental_period: Mapped[str] = mapped_column(Text, nullable=False)
    upload_text: Mapped[str] = mapped_column(Text, nullable=False)
    identity_text: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    upload_date: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text)

    latitude: Mapped[float | None] = mapped_column(Double)
    longitude: Mapped[float | None] = mapped_column(Double)
    geocode_precision: Mapped[str | None] = mapped_column(Text)

    raw_crawled_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    synced_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )

    feature: Mapped[HouseFeature | None] = relationship(
        back_populates="house", cascade="all, delete-orphan", uselist=False
    )
    images: Mapped[list[HouseImage]] = relationship(
        back_populates="house",
        cascade="all, delete-orphan",
        order_by="HouseImage.sort_order",
    )
    texts: Mapped[list[HouseText]] = relationship(
        back_populates="house",
        cascade="all, delete-orphan",
        order_by="(HouseText.category, HouseText.sort_order)",
    )
    facilities: Mapped[list[HouseFacility]] = relationship(
        back_populates="house",
        cascade="all, delete-orphan",
        order_by="(HouseFacility.source, HouseFacility.sort_order)",
    )
    stops: Mapped[list[HouseStop]] = relationship(
        back_populates="house",
        cascade="all, delete-orphan",
        order_by="(HouseStop.mode, HouseStop.sort_order)",
    )


class LandlordListing(Base):
    """會員自刊資料；基本房源、刊登設備與照片仍使用既有 house 子表。"""

    __tablename__ = "landlord_listing"
    __table_args__ = (
        ForeignKeyConstraint(["house_id"], ["wow.house.id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["owner_user_id"], ["wow.users.user_id"]),
        ForeignKeyConstraint(["analysis_run_id"], ["wow.detection_run.run_id"], ondelete="SET NULL", name="fk_landlord_analysis_run"),
        UniqueConstraint("owner_user_id", "request_key", name="uq_landlord_request"),
        CheckConstraint("status IN ('unpublished', 'published', 'withdrawn')", name="ck_landlord_status"),
        CheckConstraint("analysis_status IN ('pending', 'done', 'failed')", name="ck_landlord_analysis_status"),
        CheckConstraint("contact_role IN ('landlord', 'agent')", name="ck_landlord_contact_role"),
        CheckConstraint("deposit >= 0 AND management_fee >= 0", name="ck_landlord_fees"),
        Index("ix_landlord_owner_updated", "owner_user_id", "updated_at"),
        Index("ix_landlord_status_updated", "status", "updated_at"),
    )

    house_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    owner_user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    request_key: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="unpublished", server_default="unpublished")
    analysis_status: Mapped[str] = mapped_column(Text, nullable=False, default="pending", server_default="pending")
    analysis_run_id: Mapped[str | None] = mapped_column(Text)
    # 人工確認與影像證據分開；NULL 為未確認，空陣列為確認不列任何設備。
    confirmed_facilities: Mapped[list[str] | None] = mapped_column(JSONB)
    confirmation_snapshot: Mapped[str | None] = mapped_column(Text)
    deposit: Mapped[int] = mapped_column(Integer, nullable=False)
    management_fee: Mapped[int] = mapped_column(Integer, nullable=False)
    rental_subsidy: Mapped[bool] = mapped_column(Boolean, nullable=False)
    additional_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # 聯絡資料僅供擁有者編輯；公開詳情須另檢查房東明確同意。
    contact_name: Mapped[str] = mapped_column(Text, nullable=False)
    contact_phone: Mapped[str] = mapped_column(Text, nullable=False)
    contact_role: Mapped[str] = mapped_column(Text, nullable=False, default="landlord")
    contact_hours: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))

    house: Mapped[House] = relationship()


class HouseFeature(Base):
    """結構化特徵（1:1，來源為 `lateterm.ml_listing_features`）。

    `rent`／`kind`／`upload_date` 不重複存放，一律以 `house` 為準。
    """

    __tablename__ = "house_feature"
    __table_args__ = (
        ForeignKeyConstraint(
            ["house_id"], ["wow.house.id"], name="fk_house_feature_house", ondelete="CASCADE"
        ),
        Index("idx_house_feature_district", "district"),
        Index("idx_house_feature_mrt", "mrt_distance_bucket"),
    )

    house_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)

    district: Mapped[str | None] = mapped_column(Text)
    road: Mapped[str | None] = mapped_column(Text)
    layout_type: Mapped[str | None] = mapped_column(Text)
    bedrooms: Mapped[int | None] = mapped_column(SmallInteger)
    living_rooms: Mapped[int | None] = mapped_column(SmallInteger)
    bathrooms: Mapped[int | None] = mapped_column(SmallInteger)
    area_ping: Mapped[float | None] = mapped_column(REAL)
    rent_per_ping: Mapped[float | None] = mapped_column(REAL)
    allow_student: Mapped[bool | None] = mapped_column(Boolean)
    allow_worker: Mapped[bool | None] = mapped_column(Boolean)
    allow_family: Mapped[bool | None] = mapped_column(Boolean)

    floor_type: Mapped[str | None] = mapped_column(Text)
    current_floor_start: Mapped[int | None] = mapped_column(SmallInteger)
    current_floor_end: Mapped[int | None] = mapped_column(SmallInteger)
    total_floor: Mapped[int | None] = mapped_column(SmallInteger)
    floor_ratio: Mapped[float | None] = mapped_column(REAL)
    is_basement: Mapped[bool | None] = mapped_column(Boolean)
    is_rooftop_addition: Mapped[bool | None] = mapped_column(Boolean)
    is_whole_building: Mapped[bool | None] = mapped_column(Boolean)

    has_mrt: Mapped[bool | None] = mapped_column(Boolean)
    mrt_distance_bucket: Mapped[str | None] = mapped_column(Text)
    nearest_mrt_distance_m: Mapped[int | None] = mapped_column(Integer)
    nearest_bus_distance_m: Mapped[int | None] = mapped_column(Integer)

    has_refrigerator: Mapped[bool | None] = mapped_column(Boolean)
    has_washing_machine: Mapped[bool | None] = mapped_column(Boolean)
    has_tv: Mapped[bool | None] = mapped_column(Boolean)
    has_air_conditioner: Mapped[bool | None] = mapped_column(Boolean)
    has_water_heater: Mapped[bool | None] = mapped_column(Boolean)
    has_bed: Mapped[bool | None] = mapped_column(Boolean)
    has_wardrobe: Mapped[bool | None] = mapped_column(Boolean)
    has_cable: Mapped[bool | None] = mapped_column(Boolean)
    has_internet: Mapped[bool | None] = mapped_column(Boolean)
    has_gas: Mapped[bool | None] = mapped_column(Boolean)
    has_sofa: Mapped[bool | None] = mapped_column(Boolean)
    has_table: Mapped[bool | None] = mapped_column(Boolean)
    has_balcony: Mapped[bool | None] = mapped_column(Boolean)
    has_elevator: Mapped[bool | None] = mapped_column(Boolean)
    has_parking: Mapped[bool | None] = mapped_column(Boolean)

    balcony_count: Mapped[int | None] = mapped_column(SmallInteger)
    facility_score: Mapped[int | None] = mapped_column(SmallInteger)
    pet_allowed: Mapped[bool | None] = mapped_column(Boolean)
    cooking_allowed: Mapped[bool | None] = mapped_column(Boolean)
    rental_period_months: Mapped[int | None] = mapped_column(SmallInteger)

    shopping_center_count: Mapped[int | None] = mapped_column(SmallInteger)
    restaurant_count: Mapped[int | None] = mapped_column(SmallInteger)
    elementary_school_count: Mapped[int | None] = mapped_column(SmallInteger)
    middle_school_count: Mapped[int | None] = mapped_column(SmallInteger)
    college_count: Mapped[int | None] = mapped_column(SmallInteger)
    nearest_elementary_school_distance_m: Mapped[int | None] = mapped_column(Integer)
    nearest_middle_school_distance_m: Mapped[int | None] = mapped_column(Integer)
    nearest_college_distance_m: Mapped[int | None] = mapped_column(Integer)

    house: Mapped[House] = relationship(back_populates="feature")


class HouseImage(Base):
    """房源圖片。`sort_order = 0` 為封面。"""

    __tablename__ = "house_image"
    __table_args__ = (
        ForeignKeyConstraint(
            ["house_id"], ["wow.house.id"], name="fk_house_image_house", ondelete="CASCADE"
        ),
        CheckConstraint(
            "media_type IN ('photo', 'video_thumb')", name="ck_house_image_media_type"
        ),
        PrimaryKeyConstraint("house_id", "sort_order", name="pk_house_image"),
    )

    house_id: Mapped[int] = mapped_column(BigInteger)
    sort_order: Mapped[int] = mapped_column(SmallInteger)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    media_type: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'photo'")
    )
    storage_key: Mapped[str | None] = mapped_column(Text)

    house: Mapped[House] = relationship(back_populates="images")


class HouseText(Base):
    """依 `category` 分組的多行文字（交通／生活／學區）。"""

    __tablename__ = "house_text"
    __table_args__ = (
        ForeignKeyConstraint(
            ["house_id"], ["wow.house.id"], name="fk_house_text_house", ondelete="CASCADE"
        ),
        PrimaryKeyConstraint(
            "house_id", "category", "sort_order", name="pk_house_text"
        ),
    )

    house_id: Mapped[int] = mapped_column(BigInteger)
    category: Mapped[str] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(SmallInteger)
    line_text: Mapped[str] = mapped_column(Text, nullable=False)

    house: Mapped[House] = relationship(back_populates="texts")


class HouseFacility(Base):
    """設備標籤（供頁面顯示）。

    `source` 區分標籤來源：`listing` 為房東表單填寫的設備（刊登資料），`vision` 為
    影像偵測投影（`backend/services/facility_projection.py`）。兩個來源各自從
    `sort_order = 0` 排序，因此主鍵含 `source`；頁面顯示時依
    `(source, sort_order)` 排序，`listing` 在前。
    """

    __tablename__ = "house_facility"
    __table_args__ = (
        ForeignKeyConstraint(
            ["house_id"],
            ["wow.house.id"],
            name="fk_house_facility_house",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "source IN ('listing', 'vision')", name="ck_house_facility_source"
        ),
        PrimaryKeyConstraint(
            "house_id", "source", "sort_order", name="pk_house_facility"
        ),
        # 照片偵測的 EXISTS 走這個索引；沒有它就得掃整張表。
        Index(
            "ix_house_facility_source_tag",
            "source",
            "tag",
            "house_id",
        ),
    )

    house_id: Mapped[int] = mapped_column(BigInteger)
    source: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'listing'")
    )
    sort_order: Mapped[int] = mapped_column(SmallInteger)
    tag: Mapped[str] = mapped_column(Text, nullable=False)

    house: Mapped[House] = relationship(back_populates="facilities")


class HouseStop(Base):
    """鄰近站點（`sort_order` 由近到遠）。目前沒有寫入來源，保留資料表供未來使用。"""

    __tablename__ = "house_stop"
    __table_args__ = (
        ForeignKeyConstraint(
            ["house_id"], ["wow.house.id"], name="fk_house_stop_house", ondelete="CASCADE"
        ),
        PrimaryKeyConstraint("house_id", "mode", "sort_order", name="pk_house_stop"),
    )

    house_id: Mapped[int] = mapped_column(BigInteger)
    mode: Mapped[str] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(SmallInteger)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    distance_m: Mapped[int] = mapped_column(Integer, nullable=False)

    house: Mapped[House] = relationship(back_populates="stops")


class MrtStation(Base):
    """捷運站參考資料（PostGIS）。"""

    __tablename__ = "mrt_station"
    __table_args__ = (
        UniqueConstraint("operator", "station_key", name="uq_mrt_station_key"),
        Index("idx_mrt_station_location", "location", postgresql_using="gist"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=False), primary_key=True)
    operator: Mapped[str] = mapped_column(Text, nullable=False)
    station_key: Mapped[str] = mapped_column(Text, nullable=False)
    name_zh: Mapped[str] = mapped_column(Text, nullable=False)
    latitude: Mapped[float] = mapped_column(Double, nullable=False)
    longitude: Mapped[float] = mapped_column(Double, nullable=False)
    # 型別上為 PostGIS 的地理點；應用程式不透過 ORM 讀寫。
    location: Mapped[str | None] = mapped_column(GeographyPoint)
    source: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
