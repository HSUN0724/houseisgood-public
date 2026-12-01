from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.deps import get_session
from backend.models.nimby import Nimby
from backend.schemas.nimby import NimbySite

router = APIRouter(prefix="/nimby", tags=["nimby"])


@router.get("", response_model=list[NimbySite])
def list_nimby(
    response: Response, session: Session = Depends(get_session)
) -> list[NimbySite]:
    """前端「顯示嫌惡設施」圖層；資料很少（約 800 筆），一次回傳、前端自己算半徑。"""
    response.headers["Cache-Control"] = "public, max-age=3600"
    return [
        NimbySite(
            id=row.id,
            category=row.category,
            name=row.name,
            subtype=row.subtype,
            address=row.address,
            lat=row.latitude,
            lng=row.longitude,
        )
        for row in session.scalars(
            select(Nimby).order_by(Nimby.category, Nimby.name)
        )
    ]
