from fastapi import APIRouter, HTTPException, Response

from backend.schemas.youbike import YouBikeStation
from backend.services import youbike_service

router = APIRouter(prefix="/youbike", tags=["youbike"])


@router.get("", response_model=list[YouBikeStation])
def list_youbike(response: Response) -> list[dict]:
    """雙北 YouBike 即時站點；快取在服務層，瀏覽器每次都要拿最新資料。"""
    response.headers["Cache-Control"] = "no-store"
    try:
        return youbike_service.get_stations()
    except Exception as error:  # noqa: BLE001 - 對外只回一致的錯誤
        raise HTTPException(502, "YouBike 資料暫時無法取得") from error
