"""操作 `wow.promo_slide`；交易由呼叫端提交。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from backend.models.promo import PromoSlide


class PromoRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_all(self) -> list[PromoSlide]:
        stmt = select(PromoSlide).order_by(PromoSlide.sort_order, PromoSlide.promo_id)
        return list(self.session.scalars(stmt))

    def list_active(self, now: datetime, limit: int) -> list[PromoSlide]:
        """啟用中、且在刊登期間內的輪播圖。"""

        stmt = (
            select(PromoSlide)
            .where(
                PromoSlide.enabled.is_(True),
                or_(PromoSlide.starts_at.is_(None), PromoSlide.starts_at <= now),
                or_(PromoSlide.ends_at.is_(None), PromoSlide.ends_at > now),
            )
            .order_by(PromoSlide.sort_order, PromoSlide.promo_id)
            .limit(limit)
        )
        return list(self.session.scalars(stmt))

    def get(self, promo_id: int) -> PromoSlide | None:
        return self.session.get(PromoSlide, promo_id)

    def next_sort_order(self) -> int:
        current = self.session.scalar(select(func.max(PromoSlide.sort_order)))
        return 0 if current is None else int(current) + 1

    def add(self, slide: PromoSlide) -> None:
        self.session.add(slide)
        # 稽核紀錄要寫 promo_id，先 flush 拿到流水號。
        self.session.flush()

    def delete(self, slide: PromoSlide) -> None:
        self.session.delete(slide)
