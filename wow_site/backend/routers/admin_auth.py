"""管理後台的登入 API 與權限依賴。

`require_admin` 只認管理員 cookie（`wow_admin_session`），不會接受會員的
`wow_session`；兩套登入完全分開。之後的 `/api/admin/*` 路由都掛在這兩個依賴上。
"""

from __future__ import annotations

from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from backend.config.settings import settings
from backend.deps import get_admin_auth_service
from backend.schemas.admin import (
    AdminChangePasswordRequest,
    AdminInfo,
    AdminLoginRequest,
    AdminLoginResponse,
    AdminMeResponse,
)
from backend.security.admin_permissions import Perm, permissions_for
from backend.security.csrf import require_trusted_origin
from backend.security.rate_limit import check as check_rate_limit
from backend.services.admin_auth_service import (
    AdminAuthService,
    AdminLoginResult,
    AdminPrincipal,
)
from backend.services.admin_errors import (
    AdminError,
    AdminNotAuthenticatedError,
    AdminPermissionDeniedError,
    InvalidAdminCredentialsError,
)


router = APIRouter(prefix="/admin/auth", tags=["管理後台"])


def _client_ip(request: Request) -> str | None:
    """取得來源 IP。

    目前直接使用連線位址；部署在反向代理後面時，要改成信任的
    `X-Forwarded-For` 第一段（見 docs/design/admin.md）。
    """

    return request.client.host if request.client else None


def to_http_error(error: AdminError) -> HTTPException:
    """把 service 的錯誤轉成 HTTP 回應。"""

    if isinstance(error, InvalidAdminCredentialsError):
        # 帳號不存在、密碼錯誤、停用、鎖定都回同一則訊息。
        return HTTPException(status_code=401, detail=str(error))

    if isinstance(error, AdminNotAuthenticatedError):
        return HTTPException(status_code=401, detail=str(error))

    if isinstance(error, AdminPermissionDeniedError):
        return HTTPException(status_code=403, detail=str(error))

    return HTTPException(status_code=400, detail=str(error))


def _admin_info(principal: AdminPrincipal | AdminLoginResult) -> AdminInfo:
    """把 service 的結果轉成 API 回應；權限由角色換算。"""

    return AdminInfo(
        id=principal.admin_id,
        email=principal.email,
        display_name=principal.display_name,
        role=principal.role.value,
        permissions=sorted(permission.value for permission in permissions_for(principal.role)),
        must_change_password=principal.must_change_password
        or principal.password_expired,
        password_expired=principal.password_expired,
    )


def _session_token(request: Request) -> str:
    return request.cookies.get(settings.admin_cookie_name, "")


def require_admin(
    request: Request,
    service: AdminAuthService = Depends(get_admin_auth_service),
) -> AdminPrincipal:
    """確認目前請求帶有有效的管理員登入資格。"""

    try:
        return service.authenticate(_session_token(request))
    except AdminError as error:
        raise to_http_error(error) from error


def require_permission(*required: Perm) -> Callable[..., AdminPrincipal]:
    """產生「需要指定權限」的依賴。

    沒登入回 401，已登入但權限不足回 403。
    """

    def dependency(
        admin: AdminPrincipal = Depends(require_admin),
    ) -> AdminPrincipal:
        # 必須先改密碼的帳號只能打 /me 與改密碼，其他一律擋掉。
        # 前端會依 /me 的旗標導頁，這裡是後端的最後一道。
        if admin.must_change_password or admin.password_expired:
            raise HTTPException(
                status_code=403, detail="需要先修改密碼才能使用其他功能"
            )

        if not set(required) <= admin.permissions:
            raise to_http_error(
                AdminPermissionDeniedError("沒有執行此操作的權限")
            )
        return admin

    return dependency


@router.post(
    "/login",
    response_model=AdminLoginResponse,
    dependencies=[Depends(require_trusted_origin)],
)
def login(
    payload: AdminLoginRequest,
    request: Request,
    response: Response,
    service: AdminAuthService = Depends(get_admin_auth_service),
) -> AdminLoginResponse:
    """核對帳密，成功後設定管理員登入 Cookie。"""

    check_rate_limit(
        "admin-login",
        _client_ip(request) or "unknown",
        settings.admin_login_rate_limit,
        settings.admin_login_rate_window_seconds,
    )

    try:
        result = service.login(
            email=str(payload.email),
            password=payload.password,
            ip=_client_ip(request),
            user_agent=request.headers.get("user-agent"),
        )
    except AdminError as error:
        raise to_http_error(error) from error

    response.set_cookie(
        key=settings.admin_cookie_name,
        value=result.session_token,
        # 不做「記住我」：管理後台一律固定 8 小時。
        max_age=result.expires_in_seconds,
        httponly=True,
        secure=settings.auth_cookie_secure,
        # 管理後台不會從其他網站連進來，用 Strict 讓跨站請求一律不帶 cookie。
        samesite="strict",
        # Next.js 的 proxy 需要看到 cookie 才能做頁面導向，因此不限於 /api。
        path="/",
    )

    return AdminLoginResponse(
        message="登入成功",
        admin=_admin_info(result),
    )


@router.post(
    "/logout",
    dependencies=[Depends(require_trusted_origin)],
)
def logout(
    request: Request,
    response: Response,
    service: AdminAuthService = Depends(get_admin_auth_service),
) -> dict:
    """撤銷登入紀錄並清除 Cookie；沒有登入也視為成功。"""

    service.logout(_session_token(request), ip=_client_ip(request))

    response.delete_cookie(
        key=settings.admin_cookie_name,
        path="/",
        secure=settings.auth_cookie_secure,
        httponly=True,
        samesite="strict",
    )

    return {"success": True, "message": "已登出"}


@router.get("/me", response_model=AdminMeResponse)
def me(admin: AdminPrincipal = Depends(require_admin)) -> AdminMeResponse:
    """回傳目前登入管理員的資料與權限。"""

    return AdminMeResponse(admin=_admin_info(admin))


@router.post(
    "/change-password",
    dependencies=[Depends(require_trusted_origin)],
)
def change_password(
    payload: AdminChangePasswordRequest,
    request: Request,
    service: AdminAuthService = Depends(get_admin_auth_service),
) -> dict:
    """自己變更密碼；成功後清除「必須變更」與延長到期日。"""

    try:
        service.change_password(
            _session_token(request),
            current_password=payload.current_password,
            new_password=payload.new_password,
            ip=_client_ip(request),
        )
    except AdminError as error:
        raise to_http_error(error) from error

    return {"success": True, "message": "密碼已更新"}
