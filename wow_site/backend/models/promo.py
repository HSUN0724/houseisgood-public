"""搜尋頁的推廣輪播，對應 `wow.promo_slide`。

名稱刻意避開 `ad` / `banner`：廣告阻擋外掛會依 class 或網址把這類元素藏起來。
"""

from __future__ import annotations

import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Identity,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.persistence.db.base import Base


class PromoSlide(Base):
    """一張輪播。`starts_at` / `ends_at` 為空表示不限。"""

    __tablename__ = "promo_slide"

    __table_args__ = (
        CheckConstraint(
            "ends_at IS NULL OR starts_at IS NULL OR ends_at > starts_at",
            name="ck_promo_slide_period",
        ),
    )

    promo_id: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    # 同時當作圖片的替代文字。
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    # 文字卡片上的說明；只填網址時預設帶入對方網站的 og:description。
    description: Mapped[str | None] = mapped_column(String(200))
    link_url: Mapped[str | None] = mapped_column(String(500))
    # NULL 表示沒有圖（只填網址且抓不到分享圖），前台改顯示文字卡片。
    storage_key: Mapped[str | None] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    starts_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
