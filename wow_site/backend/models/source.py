"""`lateterm` schema 的唯讀對應（爬蟲專案擁有）。

這些表由 `wow_site/scripts/sync_source_data.sh` 從來源 DB 全量覆蓋，結構由
爬蟲專案決定，因此：

- 只對應程式實際用到的欄位，不補齊整張表（來源新增欄位不會讓查詢失敗）。
- 不由 alembic 管理（見 `alembic/env.py` 的 `include_object`）。
- 應用程式只讀，不寫入。
"""

from __future__ import annotations

import datetime

from sqlalchemy import BigInteger, Date, DateTime, Float, Integer, Text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from backend.persistence.db.base import Base


class Listing(Base):
    """591 原始刊登（`lateterm.listing`）， `id` 與 `wow.house.id` 相同。"""

    __tablename__ = "listing"
    __table_args__ = {"schema": "lateterm"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    title: Mapped[str | None] = mapped_column(Text)
    rent: Mapped[int | None] = mapped_column(Integer)
    kind: Mapped[int | None] = mapped_column(Integer)
    images: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    source_url: Mapped[str | None] = mapped_column(Text)
    full_address: Mapped[str | None] = mapped_column(Text)
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    geocode_precision: Mapped[str | None] = mapped_column(Text)
    geocode_source: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    rental_period: Mapped[str | None] = mapped_column(Text)
    deposit: Mapped[str | None] = mapped_column(Text)
    management_fee: Mapped[str | None] = mapped_column(Text)
    water_fee: Mapped[str | None] = mapped_column(Text)
    electricity_fee: Mapped[str | None] = mapped_column(Text)
    rent_includes: Mapped[str | None] = mapped_column(Text)
    service_fee: Mapped[str | None] = mapped_column(Text)
    parking_fee: Mapped[str | None] = mapped_column(Text)
    fk_source_listing_id: Mapped[int | None] = mapped_column(BigInteger)
    upload_date: Mapped[datetime.date | None] = mapped_column(Date)
    # 詳情頁最後一次被抓取的時間；儀表板用來判斷同步是否停擺。
    crawled_time: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True)
    )


class SourceListing(Base):
    """來源刊登狀態（`lateterm.source_listings`）；`is_active` 決定是否進搜尋。"""

    __tablename__ = "source_listings"
    __table_args__ = {"schema": "lateterm"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    source_listing_id: Mapped[int] = mapped_column(BigInteger)
    is_active: Mapped[bool] = mapped_column()
    # 第一次／最後一次在來源站台看到這筆刊登；下架時間由同步腳本寫入。
    # 儀表板的「今日新增」「今日下架」與「同步是否停擺」都看這三個欄位。
    first_seen_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    last_seen_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    delisted_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True)
    )


class Feature(Base):
    """結構化特徵（`lateterm.ml_listing_features`）。

    外鍵 `source_listing_fk` 指向 `source_listings.id`，不是 `listing.id`。
    """

    __tablename__ = "ml_listing_features"
    __table_args__ = {"schema": "lateterm"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    source_listing_fk: Mapped[int] = mapped_column(BigInteger)
    kind: Mapped[int | None] = mapped_column()
    layout_type: Mapped[str | None] = mapped_column(Text)
    bedrooms: Mapped[int | None] = mapped_column()
    living_rooms: Mapped[int | None] = mapped_column()
    bathrooms: Mapped[int | None] = mapped_column()
    area_ping: Mapped[float | None] = mapped_column(Float)
    district: Mapped[str | None] = mapped_column(Text)
    floor_type: Mapped[str | None] = mapped_column(Text)
    current_floor_start: Mapped[int | None] = mapped_column()
    current_floor_end: Mapped[int | None] = mapped_column()
    total_floor: Mapped[int | None] = mapped_column()
    floor_ratio: Mapped[float | None] = mapped_column(Float)
    is_basement: Mapped[bool] = mapped_column()
    is_rooftop_addition: Mapped[bool] = mapped_column()
    is_whole_building: Mapped[bool] = mapped_column()
    nearest_mrt_distance_m: Mapped[int | None] = mapped_column()
    nearest_bus_distance_m: Mapped[int | None] = mapped_column()
    has_refrigerator: Mapped[bool] = mapped_column()
    has_washing_machine: Mapped[bool] = mapped_column()
    has_tv: Mapped[bool] = mapped_column()
    has_air_conditioner: Mapped[bool] = mapped_column()
    has_water_heater: Mapped[bool] = mapped_column()
    has_bed: Mapped[bool] = mapped_column()
    has_wardrobe: Mapped[bool] = mapped_column()
    has_cable: Mapped[bool] = mapped_column()
    has_internet: Mapped[bool] = mapped_column()
    has_gas: Mapped[bool] = mapped_column()
    has_sofa: Mapped[bool] = mapped_column()
    has_table: Mapped[bool] = mapped_column()
    has_balcony: Mapped[bool] = mapped_column()
    has_elevator: Mapped[bool] = mapped_column()
    has_parking: Mapped[bool] = mapped_column()
    cooking_allowed: Mapped[bool] = mapped_column()
    pet_allowed: Mapped[bool] = mapped_column()
