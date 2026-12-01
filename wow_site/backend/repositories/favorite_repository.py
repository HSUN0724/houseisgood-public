"""會員收藏的資料存取（`wow.favorite`）。"""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend.models.interaction import Favorite


class FavoriteRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def listing_ids(self, user_id: int) -> list[int]:
        """最近加入的在前。"""
        return list(
            self.session.scalars(
                select(Favorite.listing_id)
                .where(Favorite.user_id == user_id)
                .order_by(Favorite.created_at.desc())
            )
        )

    def exists(self, user_id: int, listing_id: int) -> bool:
        return (
            self.session.get(Favorite, (user_id, listing_id)) is not None
        )

    def add(self, user_id: int, listing_id: int) -> None:
        if not self.exists(user_id, listing_id):
            self.session.add(Favorite(user_id=user_id, listing_id=listing_id))
            self.session.commit()

    def remove(self, user_id: int, listing_id: int) -> None:
        self.session.execute(
            delete(Favorite).where(
                Favorite.user_id == user_id, Favorite.listing_id == listing_id
            )
        )
        self.session.commit()
