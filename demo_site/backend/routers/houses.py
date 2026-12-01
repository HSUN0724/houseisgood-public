from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.deps import get_house_service
from backend.schemas.house import HouseDetailResponse, HouseListResponse, HouseQuery
from backend.services.house_service import HouseService

router = APIRouter(prefix="/houses", tags=["houses"])


@router.get("", response_model=HouseListResponse)
def list_houses(
    query: Annotated[HouseQuery, Query()],
    service: HouseService = Depends(get_house_service),
):
    return service.search_houses(query)


@router.get("/{house_id}", response_model=HouseDetailResponse)
def get_house_detail(house_id: str, service: HouseService = Depends(get_house_service)):
    result = service.get_house_detail(house_id)
    if result is None:
        raise HTTPException(status_code=404, detail="House not found")
    return result
