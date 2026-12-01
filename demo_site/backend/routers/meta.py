from fastapi import APIRouter, Depends

from backend.deps import get_house_service
from backend.services.house_service import HouseService
from pydantic import BaseModel


class CountedOption(BaseModel):
    value: str
    count: int


class MetaResponse(BaseModel):
    districts: list[CountedOption]
    mrt_buckets: list[CountedOption]


router = APIRouter(prefix="/meta", tags=["meta"])


@router.get("/districts", response_model=MetaResponse)
def list_districts(service: HouseService = Depends(get_house_service)):
    return MetaResponse(
        districts=[CountedOption(value=d, count=c) for d, c in service.list_districts()],
        mrt_buckets=[CountedOption(value=b, count=c) for b, c in service.list_mrt_buckets()],
    )
