"""在地 POI（`wow.place`）。

由 `scripts/import_places.py` 從自架 Nominatim 的 OSM 圖資匯入，供 AI 助手回答
「靠近麥當勞／便利商店」這類距離問題。名稱、品牌與中文類別別名都放在
`search_text`，查詢時用子字串比對；整張表約數萬列，直接掃描即可。
"""

from __future__ import annotations

import datetime

from sqlalchemy import BigInteger, DateTime, Float, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from backend.persistence.db.base import Base


class Place(Base):
    __tablename__ = "place"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    brand: Mapped[str | None] = mapped_column(Text)
    # OSM 的 class:type，例如 shop:convenience。
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    # 中文類別別名，例如「便利商店 超商 小七」。
    label: Mapped[str] = mapped_column(Text, nullable=False)
    search_text: Mapped[str] = mapped_column(Text, nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    refreshed_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
