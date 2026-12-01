"""管理後台的管理員帳號 API。

規則都在 `backend/services/admin_account_service.py`（CLI 也用同一支），
這裡只負責驗證請求、把錯誤轉成 HTTP 狀態，以及回傳一次性密碼。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from backend.deps import get_admin_account_service
from backend.routers.admin_auth import require_permission
from backend.schemas.admin_accounts import (
    AdminAccountCreateRequest,
    AdminAccountInfo,
    AdminAccountList,
    AdminAccountUpdateRequest,
    AdminAccountWithPassword,
)
from backend.security.admin_permissions import Perm, Role
from backend.security.csrf import require_trusted_origin
from backend.services.admin_auth_service import AdminPrincipal
from backend.services.admin_account_service import AdminAccountService
from backend.services.admin_errors import (
    AdminAccountExistsError,
    AdminError,
    AdminNotFoundError,
    LastSuperAdminError,
    WeakAdminPasswordError,
)


router = APIRouter(prefix="/admin/admins", tags=["管理後台"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _to_http_error(error: Exception) -> HTTPException:
    if isinstance(error, AdminNotFoundError):
        return HTTPException(status_code=404, detail=str(error))
    if isinstance(error, AdminAccountExistsError):
        return HTTPException(status_code=409, detail=str(error))
    if isinstance(error, LastSuperAdminError):
        return HTTPException(status_code=409, detail=str(error))
    if isinstance(error, (WeakAdminPasswordError, ValueError)):
        return HTTPException(status_code=422, detail=str(error))
    return HTTPException(status_code=400, detail=str(error))


def _info(admin) -> AdminAccountInfo:
    return AdminAccountInfo(
        id=admin.admin_id,
        email=admin.email,
        display_name=admin.display_name,
        role=admin.role,
        status=admin.status,
        must_change_password=bool(admin.must_change_password),
        password_expires_at=admin.password_expires_at,
        last_login_at=admin.last_login_at,
        created_at=admin.created_at,
    )


@router.get("", response_model=AdminAccountList)
def list_admins(
    service: AdminAccountService = Depends(get_admin_account_service),
    _admin: AdminPrincipal = Depends(require_permission(Perm.ADMIN_MANAGE)),
) -> AdminAccountList:
    """列出所有管理員；不含密碼雜湊。"""

    return AdminAccountList(admins=[_info(row) for row in service.list_admins()])


@router.post(
    "",
    response_model=AdminAccountWithPassword,
    dependencies=[Depends(require_trusted_origin)],
)
def create_admin(
    payload: AdminAccountCreateRequest,
    request: Request,
    service: AdminAccountService = Depends(get_admin_account_service),
    admin: AdminPrincipal = Depends(require_permission(Perm.ADMIN_MANAGE)),
) -> AdminAccountWithPassword:
    """建立管理員，回傳一次性密碼（只顯示這一次）。"""

    try:
        created, password = service.create_generated(
            email=str(payload.email),
            display_name=payload.display_name,
            role=Role(payload.role),
            actor="api",
            actor_admin_id=admin.admin_id,
        )
    except AdminError as error:
        raise _to_http_error(error) from error
    except ValueError as error:
        raise _to_http_error(error) from error

    return AdminAccountWithPassword(admin=_info(created), initial_password=password)


@router.patch(
    "/{admin_id}",
    response_model=AdminAccountInfo,
    dependencies=[Depends(require_trusted_origin)],
)
def update_admin(
    admin_id: int,
    payload: AdminAccountUpdateRequest,
    request: Request,
    service: AdminAccountService = Depends(get_admin_account_service),
    actor: AdminPrincipal = Depends(require_permission(Perm.ADMIN_MANAGE)),
) -> AdminAccountInfo:
    """改角色或啟停帳號。"""

    try:
        target = service.get_admin(admin_id)
        current = target

        if payload.role is not None:
            current = service.set_role(
                email=target.email,
                role=Role(payload.role),
                actor="api",
                actor_admin_id=actor.admin_id,
            )
        if payload.enabled is not None:
            current = service.set_status(
                email=target.email,
                enabled=payload.enabled,
                actor="api",
                actor_admin_id=actor.admin_id,
            )
    except AdminError as error:
        raise _to_http_error(error) from error
    except ValueError as error:
        raise _to_http_error(error) from error

    return _info(current)


@router.post(
    "/{admin_id}/reset-password",
    response_model=AdminAccountWithPassword,
    dependencies=[Depends(require_trusted_origin)],
)
def reset_password(
    admin_id: int,
    request: Request,
    service: AdminAccountService = Depends(get_admin_account_service),
    actor: AdminPrincipal = Depends(require_permission(Perm.ADMIN_MANAGE)),
) -> AdminAccountWithPassword:
    """重設成一次性密碼；該帳號所有裝置會被登出。"""

    try:
        target = service.get_admin(admin_id)
        updated, password = service.reset_password_generated(
            email=target.email,
            actor="api",
            actor_admin_id=actor.admin_id,
        )
    except AdminError as error:
        raise _to_http_error(error) from error

    return AdminAccountWithPassword(admin=_info(updated), initial_password=password)


@router.post(
    "/{admin_id}/force-password-change",
    response_model=AdminAccountInfo,
    dependencies=[Depends(require_trusted_origin)],
)
def force_password_change(
    admin_id: int,
    request: Request,
    service: AdminAccountService = Depends(get_admin_account_service),
    actor: AdminPrincipal = Depends(require_permission(Perm.ADMIN_MANAGE)),
) -> AdminAccountInfo:
    """要求該帳號下次登入先改密碼（不換密碼）。"""

    try:
        target = service.get_admin(admin_id)
        updated = service.force_password_change(
            email=target.email,
            actor="api",
            actor_admin_id=actor.admin_id,
        )
    except AdminError as error:
        raise _to_http_error(error) from error

    return _info(updated)
