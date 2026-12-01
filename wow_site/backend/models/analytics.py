"""`app` schema 的唯讀對應（影像推論與交通計算結果）。

這些表由 take5 的批次流程在來源 DB 產生，再由
`wow_site/scripts/sync_source_data.sh` 全量同步到本站資料庫，因此：

- 只對應程式實際用到的欄位。
- 只讀，不寫入。
- 不由 alembic 管理（見 `alembic/env.py` 的 `include_object`）。
"""

from __future__ import annotations

import datetime

from sqlalchemy import BigInteger, DateTime, Float, Integer, SmallInteger, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.persistence.db.base import Base


class ListingImageDetection(Base):
    """每張照片的物件偵測結果（`app.image_detections`）。

    `position` 從 1 開始，對應 `lateterm.listing.images` 的順序。

    名稱刻意加上 `Listing`，與本站 `wow.image_detection`（另一個偵測流程、
    以 storage_key 為鍵）區分。
    """

    __tablename__ = "image_detections"
    __table_args__ = {"schema": "app"}

    listing_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    position: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    label: Mapped[str] = mapped_column(String(40), primary_key=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)


class ListingInference(Base):
    """已跑過影像推論的刊登（`app.listing_inference`）。"""

    __tablename__ = "listing_inference"
    __table_args__ = {"schema": "app"}

    listing_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    inferred_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    image_count: Mapped[int] = mapped_column(Integer, nullable=False)
    model: Mapped[str] = mapped_column(String(80), nullable=False)


class ListingTransit(Base):
    """最近的捷運站與公車站（`app.listing_transit`）。"""

    __tablename__ = "listing_transit"
    __table_args__ = {"schema": "app"}

    listing_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    mrt_station_key: Mapped[str | None] = mapped_column(String)
    mrt_station_name: Mapped[str | None] = mapped_column(Text)
    mrt_distance_m: Mapped[int | None] = mapped_column(Integer)
    bus_stop_uid: Mapped[str | None] = mapped_column(String)
    bus_stop_name: Mapped[str | None] = mapped_column(Text)
    bus_distance_m: Mapped[int | None] = mapped_column(Integer)
    computed_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
