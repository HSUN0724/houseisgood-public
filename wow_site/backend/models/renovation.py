"""照片推估的裝潢等級（`wow.listing_renovation`）。

由 `scripts/classify_renovation.py` 批次寫入：照片向量（SigLIP 2 + DINOv2）接邏輯
迴歸，見 `scripts/train_renovation.py`。

`listing_id` 對應 `lateterm.listing.id`，刻意**不設外鍵**：`lateterm` 由同步腳本
整表覆蓋（`scripts/sync_source_data.py`），設了外鍵會擋住同步或被連帶刪除。

三個機率都存下來，而不只存等級：搜尋時依「所選等級的機率」排序，最有把握的
房源排在最前面；中等這類模糊的等級不必硬切門檻而整批消失。
"""

from __future__ import annotations

import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, Float, Index, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from backend.persistence.db.base import Base

RENOVATION_TIER_VALUES = ("basic", "standard", "premium")


class ListingRenovation(Base):
    __tablename__ = "listing_renovation"
    __table_args__ = (
        CheckConstraint(
            "tier IN ('basic', 'standard', 'premium')", name="ck_listing_renovation_tier"
        ),
        Index("ix_listing_renovation_tier", "tier"),
    )

    listing_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    tier: Mapped[str] = mapped_column(Text, nullable=False)
    p_basic: Mapped[float] = mapped_column(Float, nullable=False)
    p_standard: Mapped[float] = mapped_column(Float, nullable=False)
    p_premium: Mapped[float] = mapped_column(Float, nullable=False)
    # 分類器（向量模型 + 內容雜湊）；換模型重跑時才分得出新舊結果。
    model: Mapped[str] = mapped_column(Text, nullable=False)
    # 送進模型的那幾張照片（591 原始網址）的雜湊；房東換照片時據此重算。
    # 只有批次腳本會用到，網站查詢不載入（deferred），也就不依賴這個欄位已建立。
    photos_fingerprint: Mapped[str | None] = mapped_column(Text, deferred=True)
    analyzed_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )

    def probability(self, tier: str) -> float:
        return getattr(self, f"p_{tier}")
