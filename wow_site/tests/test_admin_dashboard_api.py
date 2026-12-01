"""儀表板 API 的接線與回應契約（不連資料庫）。"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.deps import get_admin_auth_service, get_admin_dashboard_service
from backend.routers.admin_auth import require_admin
from backend.routers.admin_dashboard import router
from backend.security.admin_permissions import Role, permissions_for
from backend.services.admin_auth_service import AdminPrincipal
from backend.services.admin_errors import AdminNotAuthenticatedError

DASHBOARD_KEYS = {
    "generated_at",
    "listings",
    "freshness",
    "quality",
    "members",
    "landlord",
    "system",
}


def principal(role: Role = Role.SUPER_ADMIN) -> AdminPrincipal:
    return AdminPrincipal(
        admin_id=1,
        email="ops@wow.idv.tw",
        display_name="測試管理員",
        role=role,
        permissions=permissions_for(role),
    )


class FakeAuthService:
    """只實作 `authenticate`；儀表板不會用到其他方法。"""

    def __init__(self, admin: AdminPrincipal | None = None, error: Exception | None = None):
        self.admin = admin
        self.error = error

    def authenticate(self, _token: str) -> AdminPrincipal:
        if self.error is not None:
            raise self.error
        assert self.admin is not None
        return self.admin


class FakeDashboardService:
    def __init__(self) -> None:
        self.calls = 0
        self.trend_days: int | None = None

    def overview(self) -> dict[str, Any]:
        self.calls += 1
        return payload()

    def quality_listings(self, key: str, *, page: int = 1, per_page: int = 50):
        self.calls += 1
        if key == "nope":
            return None
        return {
            "key": key,
            "label": "無座標",
            "total": 32,
            "page": page,
            "per_page": per_page,
            "pages": 1,
            "items": [
                {
                    "id": 11071,
                    "title": "測試",
                    "rent": 10500,
                    "address": "台北市南港區",
                    "district": "南港區",
                    "source_url": "https://example.com/1",
                }
            ],
        }

    def trends(self, *, days: int = 30) -> dict[str, Any]:
        self.calls += 1
        self.trend_days = days
        return {
            "generated_at": "2026-11-01T10:39:59Z",
            "days": days,
            "new_listings": [{"date": "2026-11-01", "count": 0}],
            "delisted": [{"date": "2026-11-01", "count": 0}],
            "new_users": [{"date": "2026-11-01", "count": 1}],
            "logins": [{"date": "2026-11-01", "count": 4}],
        }


def payload() -> dict[str, Any]:
    return {
        "generated_at": "2026-11-01T10:39:59Z",
        "listings": {
            "total": 24686,
            "active": 11847,
            "new_today": 0,
            "delisted_today": 0,
            "new_7d": 14247,
        },
        "freshness": [
            {
                "key": "crawl_scan",
                "label": "591 列表掃描",
                "last_at": "2026-10-30T18:16:25Z",
                "age_hours": 40.4,
                "warn_hours": 24,
                "stale_hours": 36,
                "status": "stale",
            }
        ],
        "quality": [{"key": "no_coord", "label": "無座標", "count": 32}],
        "members": {
            "users": 10,
            "users_today": 1,
            "active_7d": 10,
            "sessions": 12,
            "favorites": 11,
            "conversations": 27,
        },
        "landlord": {"by_status": {"unpublished": 1, "published": 0, "withdrawn": 0}},
        "system": {
            "db_size_bytes": 291485375,
            "alembic_current": "20261102_01",
            "alembic_head": "20261102_01",
            "alembic_in_sync": True,
            "app_version": "1.1.0",
            "environment": "dev",
        },
    }


def build_app(
    *,
    admin: AdminPrincipal | None = None,
    error: Exception | None = None,
    service: FakeDashboardService | None = None,
) -> FastAPI:
    app = FastAPI()
    app.include_router(router, prefix="/api")
    app.dependency_overrides[get_admin_auth_service] = lambda: FakeAuthService(
        admin, error
    )
    app.dependency_overrides[get_admin_dashboard_service] = lambda: (
        service or FakeDashboardService()
    )
    return app


def test_dashboard_requires_login():
    client = TestClient(build_app(error=AdminNotAuthenticatedError("請先登入")))

    response = client.get("/api/admin/dashboard")

    # 未登入是 401（不是 403）：前端才分得出「要重新登入」與「權限不足」。
    assert response.status_code == 401
    assert response.json() == {"detail": "請先登入"}


@pytest.mark.parametrize("role", list(Role))
def test_dashboard_is_available_to_every_role(role):
    client = TestClient(build_app(admin=principal(role)))

    response = client.get("/api/admin/dashboard")

    assert response.status_code == 200
    assert response.json()["listings"]["active"] == 11847


def test_dashboard_needs_dashboard_permission():
    # 三種角色都有 dashboard:view，所以直接造一個沒有的管理員；
    # 之後若有新角色被排除，這條測試會先發現。
    limited = AdminPrincipal(
        admin_id=9,
        email="limited@wow.idv.tw",
        display_name="受限",
        role=Role.OPERATOR,
        permissions=frozenset(),
    )
    service = FakeDashboardService()
    app = FastAPI()
    app.include_router(router, prefix="/api")
    app.dependency_overrides[require_admin] = lambda: limited
    app.dependency_overrides[get_admin_dashboard_service] = lambda: service

    response = TestClient(app).get("/api/admin/dashboard")

    assert response.status_code == 403
    # 權限不足時不該去查資料庫。
    assert service.calls == 0


def test_dashboard_response_matches_schema():
    client = TestClient(build_app(admin=principal()))

    body = client.get("/api/admin/dashboard").json()

    assert set(body) == DASHBOARD_KEYS
    assert set(body["listings"]) == {
        "total",
        "active",
        "new_today",
        "delisted_today",
        "new_7d",
    }
    assert set(body["freshness"][0]) == {
        "key",
        "label",
        "last_at",
        "age_hours",
        "warn_hours",
        "stale_hours",
        "status",
    }
    assert set(body["quality"][0]) == {"key", "label", "count"}
    assert set(body["members"]) == {
        "users",
        "users_today",
        "active_7d",
        "sessions",
        "favorites",
        "conversations",
    }
    assert set(body["system"]) == {
        "db_size_bytes",
        "alembic_current",
        "alembic_head",
        "alembic_in_sync",
        "app_version",
        "environment",
    }


def test_trends_contract_and_days():
    service = FakeDashboardService()
    client = TestClient(build_app(admin=principal(), service=service))

    body = client.get("/api/admin/dashboard/trends?days=7").json()

    assert set(body) == {
        "generated_at",
        "days",
        "new_listings",
        "delisted",
        "new_users",
        "logins",
    }
    assert body["days"] == 7
    assert service.trend_days == 7
    assert set(body["new_listings"][0]) == {"date", "count"}


def test_trends_defaults_to_30_days():
    service = FakeDashboardService()
    client = TestClient(build_app(admin=principal(), service=service))

    body = client.get("/api/admin/dashboard/trends").json()

    assert body["days"] == 30


def test_trends_rejects_out_of_range():
    client = TestClient(build_app(admin=principal()))

    assert client.get("/api/admin/dashboard/trends?days=0").status_code == 422
    assert client.get("/api/admin/dashboard/trends?days=91").status_code == 422


def test_quality_list_contract():
    client = TestClient(build_app(admin=principal()))

    body = client.get("/api/admin/dashboard/quality/no_coord").json()

    assert set(body) == {
        "key",
        "label",
        "total",
        "page",
        "per_page",
        "pages",
        "items",
    }
    assert body["items"][0]["district"] == "南港區"


def test_quality_list_unknown_key_is_404():
    client = TestClient(build_app(admin=principal()))

    assert client.get("/api/admin/dashboard/quality/nope").status_code == 404


def test_quality_list_rejects_bad_paging():
    client = TestClient(build_app(admin=principal()))

    assert (
        client.get("/api/admin/dashboard/quality/no_coord?page=0").status_code == 422
    )
    assert (
        client.get("/api/admin/dashboard/quality/no_coord?per_page=500").status_code
        == 422
    )
