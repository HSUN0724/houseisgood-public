"""房源明細與比較。

比較需要登入（與 take5 一致）：房價與設備的取捨屬於會員功能。
"""

from fastapi import APIRouter, Depends, HTTPException

from backend.deps import get_listing_service
from backend.routers.auth import get_current_user
from backend.schemas.listing import (
    CompareResponse,
    ListingDetail,
    PersonalCompareResponse,
)
from backend.schemas.search import CompareRequest, PersonalCompareRequest
from backend.services.listing_service import ListingService

router = APIRouter(tags=["listings"])


@router.get("/listings/{listing_id}", response_model=ListingDetail)
def listing_detail(
    listing_id: int,
    service: ListingService = Depends(get_listing_service),
) -> dict:
    detail = service.detail(listing_id)
    if detail is None:
        raise HTTPException(404, "找不到房屋")
    return detail


@router.post("/compare", response_model=CompareResponse)
def compare(
    body: CompareRequest,
    _=Depends(get_current_user),
    service: ListingService = Depends(get_listing_service),
) -> dict:
    try:
        return {"items": service.compare(body.listing_ids)}
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.post("/compare/personal", response_model=PersonalCompareResponse)
def personal_compare(
    body: PersonalCompareRequest,
    _=Depends(get_current_user),
    service: ListingService = Depends(get_listing_service),
) -> dict:
    try:
        return service.personal_compare(body.listing_ids, body.criteria)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
