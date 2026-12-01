"""會員收藏。"""

from fastapi import APIRouter, Depends, HTTPException

from backend.deps import get_favorite_service
from backend.schemas.listing import FavoriteList
from backend.routers.auth import get_current_user
from backend.security.csrf import require_trusted_origin
from backend.services.favorite_service import FavoriteService, ListingNotFoundError

router = APIRouter(prefix="/favorites", tags=["favorites"])


@router.get("", response_model=FavoriteList)
def list_favorites(
    user=Depends(get_current_user),
    service: FavoriteService = Depends(get_favorite_service),
) -> dict:
    return service.list(user.user_id)


@router.put(
    "/{listing_id}",
    dependencies=[Depends(require_trusted_origin)],
)
def add_favorite(
    listing_id: int,
    user=Depends(get_current_user),
    service: FavoriteService = Depends(get_favorite_service),
) -> dict:
    try:
        service.add(user.user_id, listing_id)
    except ListingNotFoundError as error:
        raise HTTPException(404, "找不到房屋或刊登已下架") from error
    return {"ok": True}


@router.delete(
    "/{listing_id}",
    dependencies=[Depends(require_trusted_origin)],
)
def remove_favorite(
    listing_id: int,
    user=Depends(get_current_user),
    service: FavoriteService = Depends(get_favorite_service),
) -> dict:
    service.remove(user.user_id, listing_id)
    return {"ok": True}
