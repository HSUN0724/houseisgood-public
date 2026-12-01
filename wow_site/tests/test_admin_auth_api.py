"""管理後台登入 API 的接線測試（不連資料庫）。"""

from unittest.mock import Mock

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from backend.config.settings import settings
from backend.deps import get_admin_auth_service
from backend.routers.admin_auth import require_permission, router
from backend.security.admin_permissions import Perm, Role, permissions_for
from backend.security.rate_limit import _HITS
from backend.services.admin_auth_service import (
    AdminAuthService,
    AdminLoginResult,
    AdminPrincipal,
)
from backend.services.admin_errors import (
    AdminNotAuthenticatedError,
    InvalidAdminCredentialsError,
    WrongAdminPasswordError,
)

ORIGIN = {"Origin": "http://127.0.0.1:8000"}


@pytest.fixture(autouse=True)
def reset_rate_limit():
    """限流計數是行程內共用狀態，每個測試前清空。"""

    _HITS.clear()
    yield
    _HITS.clear()


def build_app(service: Mock) -> FastAPI:
    app = FastAPI()
    app.include_router(router, prefix="/api")
    app.dependency_overrides[get_admin_auth_service] = lambda: service
    return app


def login_result(role: Role = Role.SUPER_ADMIN) -> AdminLoginResult:
    return AdminLoginResult(
        admin_id=1,
        email="ops@wow.idv.tw",
        display_name="測試管理員",
        role=role,
        expires_in_seconds=settings.admin_session_ttl_seconds,
        session_token="test-admin-token",
    )


def principal(role: Role = Role.SUPER_ADMIN) -> AdminPrincipal:
    from backend.security.admin_permissions import permissions_for

    return AdminPrincipal(
        admin_id=1,
        email="ops@wow.idv.tw",
        display_name="測試管理員",
        role=role,
        permissions=permissions_for(role),
    )


def test_login_sets_hardened_cookie(monkeypatch):
    monkeypatch.setattr(settings, "auth_cookie_secure", True)

    service = Mock(spec=AdminAuthService)
    service.login.return_value = login_result()

    with TestClient(build_app(service), headers=ORIGIN) as client:
        response = client.post(
            "/api/admin/auth/login",
            json={"email": "ops@wow.idv.tw", "password": "a-long-enough-password"},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["admin"]["role"] == "super_admin"
    assert "admin:manage" in body["admin"]["permissions"]
    # 回應不含 token 或密碼雜湊。
    assert "test-admin-token" not in response.text

    cookie = response.headers["set-cookie"].lower()
    assert "wow_admin_session=test-admin-token" in cookie
    assert "httponly" in cookie
    assert "samesite=strict" in cookie
    assert "path=/" in cookie
    assert "secure" in cookie
    assert f"max-age={settings.admin_session_ttl_seconds}" in cookie


def test_login_from_untrusted_origin_is_rejected():
    service = Mock(spec=AdminAuthService)

    with TestClient(build_app(service), headers={"Origin": "https://evil.example"}) as client:
        response = client.post(
            "/api/admin/auth/login",
            json={"email": "ops@wow.idv.tw", "password": "a-long-enough-password"},
        )

    assert response.status_code == 403
    service.login.assert_not_called()


def test_login_failure_returns_generic_message():
    service = Mock(spec=AdminAuthService)
    service.login.side_effect = InvalidAdminCredentialsError("電子郵件或密碼不正確")

    with TestClient(build_app(service), headers=ORIGIN) as client:
        response = client.post(
            "/api/admin/auth/login",
            json={"email": "ops@wow.idv.tw", "password": "wrong-password"},
        )

    assert response.status_code == 401
    assert response.json() == {"detail": "電子郵件或密碼不正確"}
    assert "set-cookie" not in response.headers


def test_login_is_rate_limited():
    service = Mock(spec=AdminAuthService)
    service.login.side_effect = InvalidAdminCredentialsError("電子郵件或密碼不正確")

    with TestClient(build_app(service), headers=ORIGIN) as client:
        for _ in range(settings.admin_login_rate_limit):
            client.post(
                "/api/admin/auth/login",
                json={"email": "ops@wow.idv.tw", "password": "wrong-password"},
            )
        response = client.post(
            "/api/admin/auth/login",
            json={"email": "ops@wow.idv.tw", "password": "wrong-password"},
        )

    assert response.status_code == 429
    assert "retry-after" in response.headers


def test_me_requires_admin_cookie():
    service = Mock(spec=AdminAuthService)
    service.authenticate.side_effect = AdminNotAuthenticatedError("請先登入")

    with TestClient(build_app(service)) as client:
        response = client.get("/api/admin/auth/me")

    assert response.status_code == 401
    # 沒有管理員 cookie 時，service 收到的是空字串。
    service.authenticate.assert_called_once_with("")


def test_me_ignores_member_session_cookie():
    """會員的 wow_session 不能當成管理員憑證。"""

    service = Mock(spec=AdminAuthService)
    service.authenticate.side_effect = AdminNotAuthenticatedError("請先登入")

    with TestClient(build_app(service)) as client:
        response = client.get(
            "/api/admin/auth/me",
            cookies={"wow_session": "member-token"},
        )

    assert response.status_code == 401
    service.authenticate.assert_called_once_with("")


def test_me_returns_role_and_permissions():
    service = Mock(spec=AdminAuthService)
    service.authenticate.return_value = principal(Role.REVIEWER)

    with TestClient(build_app(service)) as client:
        response = client.get(
            "/api/admin/auth/me",
            cookies={"wow_admin_session": "test-admin-token"},
        )

    assert response.status_code == 200
    admin = response.json()["admin"]
    assert admin["role"] == "reviewer"
    assert admin["permissions"] == sorted(admin["permissions"])
    assert "landlord:review" in admin["permissions"]
    assert "job:run" not in admin["permissions"]


def test_permission_dependency_returns_403_when_missing():
    service = Mock(spec=AdminAuthService)
    service.authenticate.return_value = principal(Role.REVIEWER)

    app = FastAPI()
    app.dependency_overrides[get_admin_auth_service] = lambda: service

    @app.post("/api/admin/jobs")
    def create_job(
        admin: AdminPrincipal = Depends(require_permission(Perm.JOB_RUN)),
    ):
        return {"role": admin.role.value}

    with TestClient(app) as client:
        response = client.post(
            "/api/admin/jobs",
            cookies={"wow_admin_session": "test-admin-token"},
        )

    assert response.status_code == 403
    assert response.json() == {"detail": "沒有執行此操作的權限"}


def test_permission_dependency_requires_login_first():
    """沒登入是 401，不是 403。"""

    service = Mock(spec=AdminAuthService)
    service.authenticate.side_effect = AdminNotAuthenticatedError("請先登入")

    app = FastAPI()
    app.dependency_overrides[get_admin_auth_service] = lambda: service

    @app.post("/api/admin/jobs")
    def create_job(
        admin: AdminPrincipal = Depends(require_permission(Perm.JOB_RUN)),
    ):
        return {"role": admin.role.value}

    with TestClient(app) as client:
        response = client.post("/api/admin/jobs")

    assert response.status_code == 401


def test_permission_dependency_allows_granted_permission():
    service = Mock(spec=AdminAuthService)
    service.authenticate.return_value = principal(Role.OPERATOR)

    app = FastAPI()
    app.dependency_overrides[get_admin_auth_service] = lambda: service

    @app.get("/api/admin/protected")
    def protected(
        admin: AdminPrincipal = Depends(require_permission(Perm.JOB_RUN)),
    ):
        return {"role": admin.role.value}

    with TestClient(app) as client:
        response = client.get(
            "/api/admin/protected",
            cookies={"wow_admin_session": "test-admin-token"},
        )

    assert response.status_code == 200
    assert response.json() == {"role": "operator"}


def test_logout_clears_cookie():
    service = Mock(spec=AdminAuthService)

    with TestClient(build_app(service), headers=ORIGIN) as client:
        response = client.post(
            "/api/admin/auth/logout",
            cookies={"wow_admin_session": "test-admin-token"},
        )

    assert response.status_code == 200
    service.logout.assert_called_once()
    cookie = response.headers["set-cookie"].lower()
    assert "wow_admin_session=" in cookie
    assert "max-age=0" in cookie or "expires=" in cookie


def test_password_change_required_blocks_other_endpoints():
    """必須改密碼時，除了 /me 與改密碼以外一律 403。"""

    service = Mock(spec=AdminAuthService)
    service.authenticate.return_value = AdminPrincipal(
        admin_id=1,
        email="ops@wow.idv.tw",
        display_name="測試管理員",
        role=Role.SUPER_ADMIN,
        permissions=permissions_for(Role.SUPER_ADMIN),
        must_change_password=True,
    )

    app = FastAPI()
    app.dependency_overrides[get_admin_auth_service] = lambda: service

    @app.get("/api/admin/jobs")
    def list_jobs(
        admin: AdminPrincipal = Depends(require_permission(Perm.JOB_VIEW)),
    ):
        return {"ok": True}

    with TestClient(app) as client:
        response = client.get(
            "/api/admin/jobs",
            cookies={"wow_admin_session": "test-admin-token"},
        )

    assert response.status_code == 403
    assert "修改密碼" in response.json()["detail"]


def test_me_reports_password_flags():
    service = Mock(spec=AdminAuthService)
    service.authenticate.return_value = AdminPrincipal(
        admin_id=1,
        email="ops@wow.idv.tw",
        display_name="測試管理員",
        role=Role.SUPER_ADMIN,
        permissions=permissions_for(Role.SUPER_ADMIN),
        must_change_password=True,
        password_expired=True,
    )

    with TestClient(build_app(service)) as client:
        response = client.get(
            "/api/admin/auth/me",
            cookies={"wow_admin_session": "test-admin-token"},
        )

    body = response.json()["admin"]
    assert body["must_change_password"] is True
    assert body["password_expired"] is True


def test_change_password_endpoint_calls_service():
    service = Mock(spec=AdminAuthService)

    with TestClient(build_app(service), headers=ORIGIN) as client:
        response = client.post(
            "/api/admin/auth/change-password",
            json={"current_password": "old-password", "new_password": "new-password"},
            cookies={"wow_admin_session": "test-admin-token"},
        )

    assert response.status_code == 200
    service.change_password.assert_called_once()
    kwargs = service.change_password.call_args.kwargs
    assert kwargs["current_password"] == "old-password"
    assert kwargs["new_password"] == "new-password"


def test_change_password_rejects_wrong_current():
    service = Mock(spec=AdminAuthService)
    service.change_password.side_effect = WrongAdminPasswordError("目前的密碼不正確")

    with TestClient(build_app(service), headers=ORIGIN) as client:
        response = client.post(
            "/api/admin/auth/change-password",
            json={"current_password": "oops", "new_password": "new-password"},
            cookies={"wow_admin_session": "test-admin-token"},
        )

    assert response.status_code == 400
    assert response.json()["detail"] == "目前的密碼不正確"
