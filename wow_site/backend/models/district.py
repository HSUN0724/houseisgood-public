"""雙北行政區邊界（`wow.district_boundary`）。

由 `scripts/import_district_boundaries.py` 從自架 Nominatim 的 OSM 圖資匯入，
供 AI 助手回答「大安區附近有麥當勞嗎」這類行政區查詢。邊界是靜態資料，
換 PBF 或行政區調整時才需要重跑匯入。
"""

from __future__ import annotations

from sqlalchemy import Index, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.persistence.db.base import Base
from backend.persistence.db.types import GeometryPolygon


class DistrictBoundary(Base):
    __tablename__ = "district_boundary"
    __table_args__ = (
        Index("idx_district_boundary_geometry", "geometry", postgresql_using="gist"),
    )

    name: Mapped[str] = mapped_column(Text, primary_key=True)
    city: Mapped[str] = mapped_column(Text, nullable=False)
    geometry: Mapped[str] = mapped_column(GeometryPolygon, nullable=False)
