"""前台的推廣輪播 API（不需登入）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response

from backend.deps import get_promo_service
from backend.schemas.promo import PromoList, PromoSlideOut
from backend.services.promo_service import PromoService

router = APIRouter(prefix="/promos", tags=["推廣輪播"])


@router.get("", response_model=PromoList)
def list_promos(
    response: Response,
    service: PromoService = Depends(get_promo_service),
) -> PromoList:
    """啟用中且在刊登期間內的輪播圖，依後台排序。"""

    # 後台改完一分鐘內前台就會看到；不必每次換頁都查資料庫。
    response.headers["Cache-Control"] = "public, max-age=60"
    return PromoList(
        slides=[
            PromoSlideOut(
                id=slide.promo_id,
                title=slide.title,
                image_url=service.image_url(slide),
                description=slide.description,
                link_url=slide.link_url,
            )
            for slide in service.list_active()
        ]
    )
