"""稽核紀錄 API（只讀）。"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query

from backend.deps import get_admin_audit_service
from backend.routers.admin_auth import require_permission
from backend.schemas.admin_audit import AdminAuditPage
from backend.security.admin_permissions import Perm
from backend.services.admin_auth_service import AdminPrincipal
from backend.services.admin_audit_service import AdminAuditService


router = APIRouter(prefix="/admin/audit", tags=["管理後台"])


@router.get("", response_model=AdminAuditPage)
def list_audit(
    action: str | None = Query(default=None, max_length=64),
    admin_id: int | None = Query(default=None, ge=1),
    created_from: datetime | None = Query(default=None),
    created_to: datetime | None = Query(default=None),
    include_login_success: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=50, ge=1, le=200),
    service: AdminAuditService = Depends(get_admin_audit_service),
    _admin: AdminPrincipal = Depends(require_permission(Perm.AUDIT_VIEW)),
) -> AdminAuditPage:
    """依條件列出稽核紀錄；預設不含每次登入成功。"""

    return service.list_entries(
        action=action,
        admin_id=admin_id,
        created_from=created_from,
        created_to=created_to,
        include_login_success=include_login_success,
        page=page,
        per_page=per_page,
    )
