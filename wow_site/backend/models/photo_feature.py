"""本站自己推估的照片特徵（`wow.listing_photo_feature`）。

格式刻意與 `app.image_detections`（YOLO 家具偵測，來源 DB 同步、唯讀）相同：
每張照片每個標籤一列。搜尋時兩者以 UNION ALL 合併（見
`backend/repositories/listing_repository.py` 的 `photo_detections`），新的照片特徵
就能沿用家具篩選、證據顯示與排名，不必另外開一條流程。

目前只有乾濕分離（`scripts/classify_bathroom.py`）：

* `dry_wet_separation`：判為硬體隔間，且信心達門檻；`confidence` 為該類機率。
* `bathroom_checked`：已推估但不是乾濕分離（沒有隔間、浴簾或不是浴室）。
  不在 `FURNITURE` 內，網站查詢不會用到，只用來記錄「這張照片已處理過」。

`listing_id` 不設外鍵：`lateterm` 由同步腳本整表覆蓋。
"""

from __future__ import annotations

import datetime

from sqlalchemy import BigInteger, DateTime, Float, Index, PrimaryKeyConstraint, SmallInteger, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from backend.persistence.db.base import Base


class ListingPhotoFeature(Base):
    __tablename__ = "listing_photo_feature"
    __table_args__ = (
        PrimaryKeyConstraint("listing_id", "position", "label", name="pk_listing_photo_feature"),
        # 篩選時以 EXISTS (label = ?) 查詢，與 app.image_detections 的用法相同。
        Index("ix_listing_photo_feature_label", "label", "listing_id"),
    )

    listing_id: Mapped[int] = mapped_column(BigInteger)
    # 從 1 開始，對應 `lateterm.listing.images` 的順序。
    position: Mapped[int] = mapped_column(SmallInteger)
    label: Mapped[str] = mapped_column(Text)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    # 分類器（向量模型 + 內容雜湊）；換模型時據此重算。
    model: Mapped[str] = mapped_column(Text, nullable=False)
    analyzed_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
