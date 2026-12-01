from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from backend.models.house import HouseProcessed, HouseRaw, HouseRawImage
from backend.schemas.house import HouseQuery


class HouseRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_detail(self, house_id: str) -> HouseRaw | None:
        stmt = (
            select(HouseRaw)
            .where(HouseRaw.house_id == house_id)
            .options(selectinload(HouseRaw.house_raw_image))
        )
        return self.session.scalar(stmt)

    def _apply_filters(self, stmt, q: HouseQuery):
        if q.district is not None and q.district != "":
            stmt = stmt.where(HouseProcessed.address_district == q.district)
        if q.rent_min is not None:
            stmt = stmt.where(HouseRaw.rent >= q.rent_min)
        if q.rent_max is not None:
            stmt = stmt.where(HouseRaw.rent <= q.rent_max)
        if q.mrt is not None and q.mrt != "":
            stmt = stmt.where(HouseProcessed.transport_mrt_distance_bucket == q.mrt)
        return stmt

    def search(self, q: HouseQuery) -> list[tuple[HouseRaw, str | None]]:
        stmt = (
            select(HouseRaw, HouseProcessed.address_district)
            .join(HouseProcessed, HouseProcessed.house_id == HouseRaw.house_id)
        )
        stmt = self._apply_filters(stmt, q)

        # 排序一律以 house_id 作 tie-breaker，確保跨頁穩定（不重複也不遺漏）。
        if q.sort == "rent_asc":
            stmt = stmt.order_by(HouseRaw.rent.asc(), HouseRaw.house_id.asc())
        elif q.sort == "rent_desc":
            stmt = stmt.order_by(HouseRaw.rent.desc(), HouseRaw.house_id.asc())
        else:  # newest
            stmt = stmt.order_by(HouseRaw.upload_date.desc(), HouseRaw.house_id.asc())

        stmt = stmt.limit(q.limit).offset(q.offset)
        return [(row, district) for row, district in self.session.execute(stmt).all()]

    def count(self, q: HouseQuery) -> int:
        stmt = select(func.count()).select_from(HouseRaw).join(
            HouseProcessed, HouseProcessed.house_id == HouseRaw.house_id
        )
        stmt = self._apply_filters(stmt, q)
        return self.session.scalar(stmt) or 0

    def cover_urls(self, house_ids: list[str]) -> dict[str, str]:
        """一次查詢取得多個房源的封面圖（sort_order == 0），回傳 house_id -> url。"""
        if not house_ids:
            return {}
        stmt = select(HouseRawImage.house_id, HouseRawImage.url).where(
            HouseRawImage.house_id.in_(house_ids), HouseRawImage.sort_order == 0
        )
        return {house_id: url for house_id, url in self.session.execute(stmt).all()}

    def districts(self) -> list[tuple[str, int]]:
        stmt = (
            select(HouseProcessed.address_district, func.count())
            .where(HouseProcessed.address_district.isnot(None), HouseProcessed.address_district != "")
            .group_by(HouseProcessed.address_district)
            .order_by(func.count().desc())
        )
        return [(d, c) for d, c in self.session.execute(stmt).all()]

    def mrt_buckets(self) -> list[tuple[str, int]]:
        stmt = (
            select(HouseProcessed.transport_mrt_distance_bucket, func.count())
            .where(HouseProcessed.transport_mrt_distance_bucket.isnot(None))
            .group_by(HouseProcessed.transport_mrt_distance_bucket)
            .order_by(HouseProcessed.transport_mrt_distance_bucket)
        )
        return [(b, c) for b, c in self.session.execute(stmt).all()]

    def add(self, row: HouseRaw) -> None:
        self.session.add(row)

    def image_url(self, house_id: str, sort_order: int) -> str | None:
        """依 (house_id, sort_order) 反查圖片網址，供偵測功能使用。"""
        stmt = select(HouseRawImage.url).where(
            HouseRawImage.house_id == house_id, HouseRawImage.sort_order == sort_order
        )
        return self.session.scalar(stmt)
