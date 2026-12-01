"""管理後台的儀表板 API。

只有一支端點：一次回傳整頁需要的數字。刻意不做分區塊的端點，因為前端
就是一次載入整頁，分成五支只會多五次往返。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.deps import get_admin_dashboard_service
from backend.routers.admin_auth import require_permission
from backend.schemas.admin_dashboard import (
    AdminDashboardResponse,
    AdminQualityListResponse,
    AdminTrendsResponse,
)
from backend.security.admin_permissions import Perm
from backend.services.admin_auth_service import AdminPrincipal
from backend.services.admin_dashboard_service import AdminDashboardService


router = APIRouter(prefix="/admin/dashboard", tags=["管理後台"])


@router.get("", response_model=AdminDashboardResponse)
def dashboard(
    service: AdminDashboardService = Depends(get_admin_dashboard_service),
    # 三種角色都有 dashboard:view；權限檢查仍寫在這裡，之後要收緊只改對照表。
    _admin: AdminPrincipal = Depends(require_permission(Perm.DASHBOARD_VIEW)),
) -> AdminDashboardResponse:
    """回傳房源、資料品質、會員、房東與系統資訊的即時統計。"""

    return service.overview()


@router.get("/trends", response_model=AdminTrendsResponse)
def trends(
    days: int = Query(default=30, ge=1, le=90),
    service: AdminDashboardService = Depends(get_admin_dashboard_service),
    _admin: AdminPrincipal = Depends(require_permission(Perm.DASHBOARD_VIEW)),
) -> AdminTrendsResponse:
    """近 N 天的每日趨勢（新增／下架、新會員／登入）。"""

    return service.trends(days=days)


@router.get("/quality/{key}", response_model=AdminQualityListResponse)
def quality_list(
    key: str,
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=50, ge=1, le=200),
    service: AdminDashboardService = Depends(get_admin_dashboard_service),
    _admin: AdminPrincipal = Depends(require_permission(Perm.DASHBOARD_VIEW)),
) -> AdminQualityListResponse:
    """某項資料品質問題的清單（上架中的房源）。"""

    result = service.quality_listings(key, page=page, per_page=per_page)
    if result is None:
        raise HTTPException(status_code=404, detail="不認得的品質項目")
    return result
