"""管理員帳號 API 的測試（真實 service + 假 repository）。"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.config.settings import Settings
from backend.deps import get_admin_account_service
from backend.routers.admin_admins import router
from backend.security.admin_permissions import Role, permissions_for
from backend.security.passwords import verify_password
from backend.services.admin_account_service import AdminAccountService
from backend.services.admin_auth_service import AdminPrincipal
from tests.admin_fakes import (
    FakeAdminRepository,
    FakeAuditRepository,
    FakeSessionRepository,
    FakeUnitOfWork,
    PASSWORD,
    make_admin,
)

ORIGIN = {"Origin": "http://localhost:3000"}


def principal(role: Role = Role.SUPER_ADMIN) -> AdminPrincipal:
    return AdminPrincipal(
        admin_id=1,
        email="boss@wow.idv.tw",
        display_name="Boss",
        role=role,
        permissions=permissions_for(role),
    )


class FakeAuthService:
    def __init__(self, admin: AdminPrincipal) -> None:
        self.admin = admin

    def authenticate(self, _token: str) -> AdminPrincipal:
        return self.admin


def build_app(rows=None, *, role: Role = Role.SUPER_ADMIN):
    admins = FakeAdminRepository(rows or [])
    sessions = FakeSessionRepository()
    audits = FakeAuditRepository()
    uow = FakeUnitOfWork()
    service = AdminAccountService(
        admins=admins,
        sessions=sessions,
        audits=audits,
        uow=uow,
        settings=Settings(_env_file=None),
    )

    app = FastAPI()
    app.include_router(router, prefix="/api")
    app.dependency_overrides[get_admin_account_service] = lambda: service
    from backend.routers.admin_auth import require_admin

    app.dependency_overrides[require_admin] = lambda: FakeAuthService(
        principal(role)
    ).admin
    return app, service, admins, sessions, audits


def test_list_requires_admin_manage():
    app, *_ = build_app(role=Role.OPERATOR)
    client = TestClient(app)

    assert client.get("/api/admin/admins").status_code == 403


def test_list_returns_accounts_without_hash():
    app, *_ = build_app([make_admin(admin_id=1), make_admin(admin_id=2, email="b@x.tw")])
    client = TestClient(app)

    response = client.get("/api/admin/admins")

    assert response.status_code == 200
    body = response.json()["admins"]
    assert len(body) == 2
    assert set(body[0]) == {
        "id",
        "email",
        "display_name",
        "role",
        "status",
        "must_change_password",
        "password_expires_at",
        "last_login_at",
        "created_at",
    }
    assert "password_hash" not in response.text


def test_create_returns_one_time_password():
    app, _, admins, *_ = build_app()
    client = TestClient(app, headers=ORIGIN)

    response = client.post(
        "/api/admin/admins",
        json={
            "email": "new@wow.idv.tw",
            "display_name": "新人",
            "role": "operator",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert len(body["initial_password"]) == 20
    assert body["admin"]["must_change_password"] is True
    assert body["admin"]["role"] == "operator"
    # 資料庫存的是雜湊，而且真的對得上那組一次性密碼。
    stored = admins.rows[0]
    assert stored.password_hash != body["initial_password"]
    assert verify_password(body["initial_password"], stored.password_hash)


def test_create_rejects_duplicate_email():
    app, *_ = build_app([make_admin(email="dup@wow.idv.tw")])
    client = TestClient(app, headers=ORIGIN)

    response = client.post(
        "/api/admin/admins",
        json={"email": "DUP@wow.idv.tw", "display_name": "重複", "role": "operator"},
    )

    assert response.status_code == 409


def test_create_requires_trusted_origin():
    app, *_ = build_app()
    client = TestClient(app)

    response = client.post(
        "/api/admin/admins",
        json={"email": "new@wow.idv.tw", "display_name": "新人", "role": "operator"},
    )

    assert response.status_code == 403


def test_update_role_and_disable():
    target = make_admin(admin_id=2, email="op@wow.idv.tw", role="operator")
    app, _, _, sessions, _ = build_app([target])
    client = TestClient(app, headers=ORIGIN)

    response = client.patch(
        f"/api/admin/admins/{target.admin_id}", json={"role": "reviewer"}
    )
    assert response.status_code == 200
    assert response.json()["role"] == "reviewer"

    response = client.patch(
        f"/api/admin/admins/{target.admin_id}", json={"enabled": False}
    )
    assert response.status_code == 200
    assert response.json()["status"] == "I"


def test_cannot_demote_last_super_admin():
    boss = make_admin(admin_id=1, role="super_admin")
    app, *_ = build_app([boss])
    client = TestClient(app, headers=ORIGIN)

    response = client.patch(
        f"/api/admin/admins/{boss.admin_id}", json={"role": "operator"}
    )

    assert response.status_code == 409
    assert "超級管理員" in response.json()["detail"]


def test_reset_password_returns_new_one_time_password():
    target = make_admin(admin_id=2, email="op@wow.idv.tw", role="operator")
    app, _, _, sessions, audits = build_app([target])
    client = TestClient(app, headers=ORIGIN)

    response = client.post(f"/api/admin/admins/{target.admin_id}/reset-password")

    assert response.status_code == 200
    body = response.json()
    assert verify_password(body["initial_password"], target.password_hash)
    assert target.must_change_password is True
    assert audits.actions()[-1] == "admin.account.password_reset"
    assert audits.entries[-1].admin_id == 1  # 操作者，不是被重設的人


def test_force_password_change_sets_flag_without_changing_password():
    target = make_admin(admin_id=2, email="op@wow.idv.tw", role="operator")
    before = target.password_hash
    app, *_ = build_app([target])
    client = TestClient(app, headers=ORIGIN)

    response = client.post(
        f"/api/admin/admins/{target.admin_id}/force-password-change"
    )

    assert response.status_code == 200
    assert target.must_change_password is True
    assert target.password_hash == before


def test_unknown_admin_is_404():
    app, *_ = build_app()
    client = TestClient(app, headers=ORIGIN)

    assert (
        client.patch("/api/admin/admins/999", json={"enabled": False}).status_code
        == 404
    )
