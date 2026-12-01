"""房源搜尋與個人化排名。"""

from fastapi import APIRouter, Depends

from backend.deps import get_search_service
from backend.schemas.listing import (
    MapSearchResponse,
    RankedSearchResponse,
    RentMedianResponse,
    SearchResponse,
)
from backend.schemas.search import RankedSearchRequest, SearchRequest
from backend.services.search_service import SearchService

router = APIRouter(tags=["search"])


@router.post("/search", response_model=SearchResponse)
def search(
    body: SearchRequest,
    service: SearchService = Depends(get_search_service),
) -> dict:
    return service.search(body)


@router.post("/search/rank", response_model=RankedSearchResponse)
def search_rank(
    body: RankedSearchRequest,
    service: SearchService = Depends(get_search_service),
) -> dict:
    return service.ranked(body.criteria, body.preferences)


@router.post("/search/map", response_model=MapSearchResponse)
def search_map(
    body: SearchRequest,
    service: SearchService = Depends(get_search_service),
) -> dict:
    return service.map_markers(body)


@router.post("/search/rent-median", response_model=RentMedianResponse)
def rent_median(
    body: SearchRequest,
    service: SearchService = Depends(get_search_service),
) -> dict:
    return service.rent_median(body)

