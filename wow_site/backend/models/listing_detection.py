"""影像偵測的去重標籤（`wow.listing_detection`）。

`app.image_detections`（YOLO，來源同步）與 `wow.listing_photo_feature`
（本站分類器）合併後，每筆 listing 每個標籤只留一列，`confidence` 取兩個
來源的最大值。搜尋的「有沒有這個家具」「偏好命中數」「必填家具」都查這張
表：213k 列，而不是 48 萬列照片層級資料再即時去重。

`listing_id` 對應 `lateterm.listing.id`，刻意**不設外鍵**：`lateterm` 由
同步腳本整表覆蓋（`scripts/sync_source_data.py`）。
"""

from __future__ import annotations

from sqlalchemy import BigInteger, Float, Index, PrimaryKeyConstraint, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.persistence.db.base import Base


class ListingDetection(Base):
    __tablename__ = "listing_detection"
    __table_args__ = (
        PrimaryKeyConstraint(
            "listing_id", "label", name="pk_listing_detection"
        ),
        # 依標籤篩選（偏好命中、`counts()`）走這顆；`confidence` 一起帶上，
        # 不必回 heap 取門檻值。
        Index(
            "ix_listing_detection_label",
            "label",
            "listing_id",
            postgresql_include=["confidence"],
        ),
    )

    listing_id: Mapped[int] = mapped_column(BigInteger)
    label: Mapped[str] = mapped_column(Text)
    # 兩個來源中最大的偵測信心；查詢時再套 `settings.detection_min_confidence`。
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
