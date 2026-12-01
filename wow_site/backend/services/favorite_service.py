"""收藏清單與加入／移除。"""

from __future__ import annotations

from backend.repositories.favorite_repository import FavoriteRepository
from backend.repositories.listing_repository import ListingRepository
from backend.services.listing_service import ListingService


class ListingNotFoundError(Exception):
    """房源不存在，或已下架／不在可收藏範圍。"""


class FavoriteService:
    def __init__(
        self,
        favorites: FavoriteRepository,
        listings: ListingRepository,
        cards: ListingService,
    ) -> None:
        self.favorites = favorites
        self.listings = listings
        self.cards = cards

    def list(self, user_id: int) -> dict:
        listing_ids = self.favorites.listing_ids(user_id)
        # 保留收藏紀錄，但不從收藏清單公開已撤下的房東房源。
        available = {
            listing.id for listing, _, _ in self.listings.rows_for(listing_ids, include_delisted=True)
        } if listing_ids else set()
        listing_ids = [listing_id for listing_id in listing_ids if listing_id in available]
        return {
            "items": (
                self.cards.cards_for(listing_ids, include_delisted=True)
                if listing_ids
                else []
            )
        }

    def add(self, user_id: int, listing_id: int) -> None:
        # 只有仍在架上的刊登可以收藏；已下架的舊收藏仍會顯示在清單裡。
        if not self.listings.rows_for([listing_id]):
            raise ListingNotFoundError(listing_id)
        self.favorites.add(user_id, listing_id)

    def remove(self, user_id: int, listing_id: int) -> None:
        self.favorites.remove(user_id, listing_id)
