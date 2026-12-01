"""`wow.place` 的查詢與整表替換。"""

from __future__ import annotations

from sqlalchemy import (
    Float,
    Text,
    column,
    delete,
    func,
    insert,
    select,
    text,
    values,
)
from sqlalchemy.orm import Session

from backend.models.district import DistrictBoundary
from backend.models.place import Place
from backend.utils.like import like_pattern


def _postgis_schema(session: Session) -> str:
    """PostGIS 安裝在獨立 schema（本專案為 `lateterm`），查詢前要放進 search_path。"""
    schema = session.execute(
        text(
            """
            select n.nspname
            from pg_extension e
            join pg_namespace n on n.oid = e.extnamespace
            where e.extname = 'postgis'
            """
        )
    ).scalar()
    return schema or "public"


def _set_postgis_search_path(session: Session) -> None:
    schema = _postgis_schema(session).replace('"', '""')
    session.execute(text(f'set local search_path to wow, public, "{schema}"'))


class PlaceRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def matching(self, keyword: str) -> list[Place]:
        keyword = keyword.strip()
        if not keyword:
            return []
        return list(
            self.session.scalars(
                select(Place).where(
                    Place.search_text.ilike(like_pattern(keyword), escape="\\")
                )
            )
        )

    def matching_in_district(self, keyword: str, district: str) -> list[Place]:
        """關鍵字符合且點位落在指定行政區邊界內的 POI。"""
        keyword = keyword.strip()
        if not keyword:
            return []
        _set_postgis_search_path(self.session)
        point = func.ST_SetSRID(
            func.ST_MakePoint(Place.longitude, Place.latitude), 4326
        )
        return list(
            self.session.scalars(
                select(Place)
                .join(DistrictBoundary, DistrictBoundary.name == district)
                .where(
                    Place.search_text.ilike(like_pattern(keyword), escape="\\"),
                    func.ST_Contains(DistrictBoundary.geometry, point),
                )
            )
        )

    def district_exists(self, district: str) -> bool:
        return (
            self.session.scalar(
                select(DistrictBoundary.name).where(
                    DistrictBoundary.name == district
                )
            )
            is not None
        )

    def ids_in_district(
        self, points: list[tuple[str, float, float]], district: str
    ) -> set[str]:
        """回傳座標落在指定行政區內的點位 id；供不在 `wow.place` 的來源使用。"""
        if not points:
            return set()
        _set_postgis_search_path(self.session)
        coordinates = values(
            column("id", Text),
            column("latitude", Float),
            column("longitude", Float),
            name="points",
        ).data(points)
        stmt = (
            select(coordinates.c.id)
            .join(DistrictBoundary, DistrictBoundary.name == district)
            .where(
                func.ST_Contains(
                    DistrictBoundary.geometry,
                    func.ST_SetSRID(
                        func.ST_MakePoint(
                            coordinates.c.longitude, coordinates.c.latitude
                        ),
                        4326,
                    ),
                )
            )
        )
        return set(self.session.scalars(stmt))

    def replace_all(self, rows: list[dict]) -> int:
        if not rows:
            raise ValueError("沒有可寫入的 POI，保留舊資料")
        self.session.execute(delete(Place))
        self.session.execute(insert(Place), rows)
        self.session.commit()
        return len(rows)
