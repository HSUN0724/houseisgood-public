"""稽核紀錄 API 的測試（真實 service + 假 repository）。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.deps import get_admin_audit_service
from backend.models.admin import AdminAuditLog
from backend.routers.admin_audit import router
from backend.security.admin_permissions import Role, permissions_for
from backend.services.admin_audit_service import AdminAuditService
from backend.services.admin_auth_service import AdminPrincipal
from tests.admin_fakes import FakeAdminRepository, make_admin

NOW = datetime(2026, 11, 2, 10, 0, tzinfo=timezone.utc)


def entry(audit_id: int, action: str, *, admin_id: int | None = 1) -> AdminAuditLog:
    return AdminAuditLog(
        audit_id=audit_id,
        admin_id=admin_id,
        action=action,
        target_type="admin_user",
        target_id="1",
        detail={"note": action},
        ip="1.2.3.4",
        created_at=NOW - timedelta(minutes=audit_id),
    )


class FakeAuditLogRepository:
    """實作 list/count，含基本的條件過濾，讓測試驗得到篩選行為。"""

    def __init__(self, rows: list[AdminAuditLog]) -> None:
        self.rows = rows
        self.calls: list[dict] = []

    def _filtered(
        self, action, admin_id, created_from, created_to, exclude_actions
    ):
        rows = self.rows
        if action:
            rows = [row for row in rows if row.action == action]
        if exclude_actions:
            rows = [row for row in rows if row.action not in exclude_actions]
        if admin_id is not None:
            rows = [row for row in rows if row.admin_id == admin_id]
        if created_from is not None:
            rows = [row for row in rows if row.created_at >= created_from]
        if created_to is not None:
            rows = [row for row in rows if row.created_at <= created_to]
        return rows

    def list_entries(
        self,
        *,
        action=None,
        admin_id=None,
        created_from=None,
        created_to=None,
        exclude_actions=(),
        limit=50,
        offset=0,
    ):
        self.calls.append({"limit": limit, "offset": offset})
        rows = self._filtered(
            action, admin_id, created_from, created_to, exclude_actions
        )
        return rows[offset : offset + limit]

    def count_entries(
        self,
        *,
        action=None,
        admin_id=None,
        created_from=None,
        created_to=None,
        exclude_actions=(),
    ):
        return len(
            self._filtered(
                action, admin_id, created_from, created_to, exclude_actions
            )
        )


def build_app(rows, role: Role = Role.SUPER_ADMIN):
    audit_repo = FakeAuditLogRepository(rows)
    admins = FakeAdminRepository([make_admin(admin_id=1)])
    service = AdminAuditService(audits=audit_repo, admins=admins)

    app = FastAPI()
    app.include_router(router, prefix="/api")
    app.dependency_overrides[get_admin_audit_service] = lambda: service

    from backend.deps import get_admin_auth_service

    class FakeAuth:
        def authenticate(self, _token):
            return AdminPrincipal(
                admin_id=1,
                email="boss@wow.idv.tw",
                display_name="Boss",
                role=role,
                permissions=permissions_for(role),
            )

    app.dependency_overrides[get_admin_auth_service] = FakeAuth
    return app


def sample_rows():
    return [
        entry(1, "admin.login.success"),
        entry(2, "admin.job.run"),
        entry(3, "admin.job.run"),
        entry(4, "admin.password.change", admin_id=None),
    ]


def test_requires_audit_view():
    client = TestClient(build_app(sample_rows(), role=Role.OPERATOR))

    assert client.get("/api/admin/audit").status_code == 403


def test_login_success_is_hidden_by_default():
    client = TestClient(build_app(sample_rows()))

    body = client.get("/api/admin/audit").json()

    actions = [row["action"] for row in body["entries"]]
    assert "admin.login.success" not in actions
    assert body["total"] == 3


def test_login_success_can_be_included():
    client = TestClient(build_app(sample_rows()))

    body = client.get("/api/admin/audit?include_login_success=true").json()

    assert body["total"] == 4


def test_filter_by_action():
    client = TestClient(build_app(sample_rows()))

    body = client.get("/api/admin/audit?action=admin.job.run").json()

    assert body["total"] == 2
    assert {row["action"] for row in body["entries"]} == {"admin.job.run"}


def test_pagination_returns_pages_metadata():
    rows = [entry(index, "admin.job.run") for index in range(1, 26)]
    client = TestClient(build_app(rows))

    body = client.get("/api/admin/audit?page=2&per_page=10").json()

    assert body["page"] == 2
    assert body["per_page"] == 10
    assert body["total"] == 25
    assert body["pages"] == 3
    assert len(body["entries"]) == 10


def test_entry_contract_and_actor_email():
    client = TestClient(build_app(sample_rows()))

    body = client.get("/api/admin/audit").json()
    first = body["entries"][0]

    assert set(first) == {
        "id",
        "action",
        "admin_id",
        "admin_email",
        "target_type",
        "target_id",
        "detail",
        "ip",
        "created_at",
    }
    # admin_id=1 對得到 admin_users 的 email。
    assert first["admin_email"] == "ops@wow.idv.tw"


def test_system_entry_has_no_email():
    client = TestClient(build_app(sample_rows()))

    body = client.get("/api/admin/audit?action=admin.password.change").json()

    assert body["entries"][0]["admin_id"] is None
    assert body["entries"][0]["admin_email"] is None
