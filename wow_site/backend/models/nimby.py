"""嫌惡設施點位（`wow.nimby`）。

由 `scripts/build_nimby.py` 產生 `frontend/data/nimby.json`，再由
`scripts/load_nimby.py` 整表替換。`location` 供 PostGIS 距離查詢；
前端透過 `GET /api/nimby` 取得圖層資料。
"""

from __future__ import annotations

import datetime

from sqlalchemy import DateTime, Double, Index, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from backend.persistence.db.base import Base
from backend.persistence.db.types import GeographyPoint


class Nimby(Base):
    __tablename__ = "nimby"
    __table_args__ = (
        Index("idx_nimby_location", "location", postgresql_using="gist"),
        Index("idx_nimby_category", "category"),
    )

    # 沿用前端 JSON 的 id（例如 nimby-hospital-tpe-1），載入時整表替換。
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    category: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    subtype: Mapped[str] = mapped_column(Text, nullable=False)
    address: Mapped[str] = mapped_column(Text, nullable=False)
    latitude: Mapped[float] = mapped_column(Double, nullable=False)
    longitude: Mapped[float] = mapped_column(Double, nullable=False)
    location: Mapped[str | None] = mapped_column(GeographyPoint)
    refreshed_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
