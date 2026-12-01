"""批次任務 API 的接線與契約（不連資料庫）。"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.deps import get_admin_auth_service, get_admin_job_service
from backend.routers.admin_jobs import router
from backend.schemas.admin_jobs import AdminJobInfo
from backend.security.admin_permissions import Role, permissions_for
from backend.services.admin_auth_service import AdminPrincipal
from backend.services.admin_job_errors import (
    AdminJobConflictError,
    AdminJobNotFoundError,
    AdminJobValidationError,
)

ORIGIN = {"Origin": "http://localhost:3000"}


def principal(role: Role = Role.SUPER_ADMIN) -> AdminPrincipal:
    return AdminPrincipal(
        admin_id=1,
        email="ops@wow.idv.tw",
        display_name="測試管理員",
        role=role,
        permissions=permissions_for(role),
    )


class FakeAuthService:
    def __init__(self, admin: AdminPrincipal | None = None) -> None:
        self.admin = admin

    def authenticate(self, _token: str) -> AdminPrincipal:
        if self.admin is None:
            from backend.services.admin_errors import AdminNotAuthenticatedError

            raise AdminNotAuthenticatedError("請先登入")
        return self.admin


def job_info(**overrides: Any) -> dict[str, Any]:
    data = {
        "id": 3,
        "key": 3,
        "label": "示範任務（成功）",
        "status": "pending",
        "runner": "server",
        "requested_at": "2026-11-02T10:00:00Z",
        "started_at": None,
        "finished_at": None,
        "duration_seconds": None,
        "exit_code": None,
        "message": None,
        "worker_id": None,
        "cancel_requested": False,
        "known": True,
    }
    data.update(overrides)
    return data


class FakeJobService:
    def __init__(self) -> None:
        self.ran: list[tuple[str, int | None]] = []
        self.run_params: list[dict | None] = []
        self.trigger_set: list[tuple] = []
        self.cancelled: list[int] = []
        self.schedules: list[dict] = []
        self.previews: list[dict] = []
        self.definitions_created: list[dict] = []
        self.definitions_updated: list[dict] = []
        self.definitions_deleted: list[str] = []
        self.notifications_changed: list[tuple] = []
        self.notifications_tested: list[tuple] = []
        self.notification_settings: list[tuple] = []
        self.error: Exception | None = None

    def overview(self) -> dict[str, Any]:
        return {
            "generated_at": "2026-11-02T10:00:00Z",
            "jobs": [
                {
                    "key": 3,
                    "label": "示範任務（成功）",
                    "description": "十秒",
                    "script": "scripts.demo_job",
                    "params": {"mode": "sleep"},
                    "runner": "server",
                    "enabled": True,
                    "estimated_seconds": 10,
                    "timeout_seconds": 120,
                    "cancellable": True,
                    "danger": False,
                    "schedule": {
                        "enabled": False,
                        "kind": "interval",
                        "every_minutes": 5,
                        "recurrence": None,
                        "next_run_at": None,
                        "last_enqueued_at": None,
                    },
                    "last_job": job_info(status="succeeded"),
                    "notifications": [{"email": "ops@wow.idv.tw", "enabled": True}],
                }
            ],
            "recent": [job_info()],
            "workers": [
                {
                    "worker_id": "host:1",
                    "runner": "server",
                    "hostname": "host",
                    "pid": 1,
                    "started_at": "2026-11-02T09:00:00Z",
                    "last_seen_at": "2026-11-02T09:59:58Z",
                    "online": True,
                    "seconds_since_seen": 2.0,
                }
            ],
            "offline_seconds": 120,
            "smtp_configured": False,
            "alert_cooldown_minutes": 30,
        }

    def detail(self, job_id: int) -> dict[str, Any]:
        if self.error is not None:
            raise self.error
        return {**job_info(id=job_id), "log_tail": "第一行"}

    def request_run(
        self, key: str, *, admin_id: int | None, params: dict | None = None, ip: str | None = None
    ):
        if self.error is not None:
            raise self.error
        self.ran.append((key, admin_id))
        self.run_params.append(params)
        return AdminJobInfo(**job_info())

    def cancel(self, job_id: int, *, admin_id: int | None, ip: str | None = None):
        if self.error is not None:
            raise self.error
        self.cancelled.append(job_id)
        return AdminJobInfo(**job_info(id=job_id, status="cancelled"))

    def list_batches(self):
        return {
            "batches": [
                {
                    "module": "scripts.demo_job",
                    "label": "示範任務",
                    "summary": "示範用的批次任務。",
                    "runner": "server",
                    "timeout_seconds": 180,
                    "estimated_seconds": 10,
                    "default_every_minutes": 60,
                    "danger": False,
                    "params": [
                        {
                            "name": "mode",
                            "label": "模式",
                            "type": "choice",
                            "default": "sleep",
                            "required": False,
                            "choices": ["sleep", "fail", "long"],
                            "help": "",
                        }
                    ],
                }
            ],
            "problems": [],
        }

    def set_trigger(self, key, *, source, condition, admin_id, ip=None):
        if self.error is not None:
            raise self.error
        self.trigger_set.append((key, source, condition))
        return self._definition(key)

    def create_definition(self, **kwargs):
        if self.error is not None:
            raise self.error
        self.definitions_created.append(kwargs)
        return {
            "key": 7,
            "label": kwargs["label"],
            "description": kwargs["description"],
            "script": kwargs["script"],
            "params": kwargs.get("params") or {},
            "runner": "server",
            "estimated_seconds": kwargs["estimated_seconds"],
            "timeout_seconds": kwargs["timeout_seconds"],
            "cancellable": True,
            "danger": False,
            "enabled": True,
            "alert_cooldown_minutes": None,
            "schedule": {
                "enabled": False,
                "kind": "interval",
                "every_minutes": kwargs["default_every_minutes"],
                "recurrence": None,
                "next_run_at": None,
                "last_enqueued_at": None,
            },
            "last_job": None,
        }

    def add_notification(self, key, **kwargs):
        if self.error is not None:
            raise self.error
        self.notifications_changed.append(("add", key, kwargs.get("email")))
        return self._definition(key, notifications=[{"email": kwargs["email"], "enabled": True}])

    def set_notification_enabled(self, key, **kwargs):
        if self.error is not None:
            raise self.error
        self.notifications_changed.append(
            ("toggle", key, kwargs.get("email"), kwargs.get("enabled"))
        )
        return self._definition(
            key,
            notifications=[{"email": kwargs["email"], "enabled": kwargs["enabled"]}],
        )

    def update_notification_settings(self, key, **kwargs):
        if self.error is not None:
            raise self.error
        self.notification_settings.append(
            (key, kwargs.get("alert_cooldown_minutes"))
        )
        return self._definition(key)

    def send_test_notification(self, key, **kwargs):
        if self.error is not None:
            raise self.error
        self.notifications_tested.append((key, kwargs.get("email")))

    def remove_notification(self, key, **kwargs):
        if self.error is not None:
            raise self.error
        self.notifications_changed.append(("remove", key, kwargs.get("email")))
        return self._definition(key, notifications=[])

    def _definition(self, key, *, notifications=None):
        return {
            "key": key,
            "label": "示範任務（成功）",
            "description": "",
            "script": "scripts.demo_job",
            "params": {"mode": "sleep"},
            "runner": "server",
            "estimated_seconds": 10,
            "timeout_seconds": 120,
            "cancellable": True,
            "danger": False,
            "enabled": True,
            "alert_cooldown_minutes": None,
            "schedule": {
                "enabled": False,
                "kind": "interval",
                "every_minutes": 5,
                "recurrence": None,
                "next_run_at": None,
                "last_enqueued_at": None,
            },
            "last_job": None,
            "notifications": notifications or [],
        }

    def delete_definition(self, key, **kwargs):
        if self.error is not None:
            raise self.error
        self.definitions_deleted.append(key)

    def update_definition(self, key, **kwargs):
        if self.error is not None:
            raise self.error
        self.definitions_updated.append({"key": key, **kwargs})
        return {
            "key": key,
            "label": kwargs.get("label") or "示範任務（成功）",
            "description": kwargs.get("description") or "",
            "script": "scripts.demo_job",
            "params": {"mode": "sleep"},
            "runner": "server",
            "estimated_seconds": 10,
            "timeout_seconds": kwargs.get("timeout_seconds") or 120,
            "cancellable": True,
            "danger": False,
            "enabled": kwargs.get("enabled") if kwargs.get("enabled") is not None else True,
            "schedule": {
                "enabled": False,
                "kind": "interval",
                "every_minutes": 5,
                "recurrence": None,
                "next_run_at": None,
                "last_enqueued_at": None,
            },
            "last_job": None,
        }

    def preview_schedule(self, **kwargs):
        if self.error is not None:
            raise self.error
        self.previews.append(kwargs)
        return {
            "next_runs": ["2026-12-01T03:00:00+08:00"],
            "warning": None,
        }

    def update_schedule(self, key: str, **kwargs):
        if self.error is not None:
            raise self.error
        self.schedules.append({"key": key, **kwargs})
        return {
            "key": key,
            "label": "示範任務（成功）",
            "description": "十秒",
            "script": "scripts.demo_job",
            "params": {"mode": "sleep"},
            "runner": "server",
            "enabled": True,
            "estimated_seconds": 10,
            "timeout_seconds": 120,
            "cancellable": True,
            "danger": False,
            "schedule": {
                "enabled": kwargs["enabled"],
                "kind": kwargs["kind"],
                "every_minutes": kwargs["every_minutes"],
                "recurrence": kwargs["recurrence"],
                "next_run_at": "2026-11-02T10:00:00Z",
                "last_enqueued_at": None,
            },
            "last_job": None,
        }


def build_app(service: FakeJobService | None = None, admin: AdminPrincipal | None = None):
    app = FastAPI()
    app.include_router(router, prefix="/api")
    app.dependency_overrides[get_admin_auth_service] = lambda: FakeAuthService(
        admin
    )
    app.dependency_overrides[get_admin_job_service] = lambda: (
        service or FakeJobService()
    )
    return app


def test_jobs_require_login():
    response = TestClient(build_app()).get("/api/admin/jobs")

    assert response.status_code == 401


def test_overview_is_available_to_every_role():
    for role in Role:
        client = TestClient(build_app(admin=principal(role)))
        response = client.get("/api/admin/jobs")
        assert response.status_code == 200, role


def test_overview_contract():
    client = TestClient(build_app(admin=principal()))

    body = client.get("/api/admin/jobs").json()

    assert set(body) == {
        "generated_at",
        "jobs",
        "recent",
        "workers",
        "offline_seconds",
        "smtp_configured",
        "alert_cooldown_minutes",
    }
    assert set(body["jobs"][0]) == {
        "key",
        "label",
        "description",
        "script",
        "params",
        "params_error",
        "command",
        "runner",
        "enabled",
        "alert_cooldown_minutes",
        "estimated_seconds",
        "timeout_seconds",
        "cancellable",
        "danger",
        "schedule",
        "last_job",
        "trigger",
        "notifications",
    }
    assert set(body["recent"][0]) >= {"id", "status", "label"}


def test_reviewer_can_view_but_not_run():
    client = TestClient(
        build_app(admin=principal(Role.REVIEWER)), headers=ORIGIN
    )

    assert client.get("/api/admin/jobs").status_code == 200
    # job:run 只有 super_admin 與 operator 有。
    assert (
        client.post("/api/admin/jobs/3/run").status_code == 403
    )


def test_run_enqueues_and_reports_pending():
    service = FakeJobService()
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.post("/api/admin/jobs/3/run")

    assert response.status_code == 200
    body = response.json()
    assert body["job"]["status"] == "pending"
    assert service.ran == [(3, 1)]


def test_run_requires_trusted_origin():
    service = FakeJobService()
    client = TestClient(build_app(service, principal()))

    response = client.post("/api/admin/jobs/3/run")

    assert response.status_code == 403
    assert service.ran == []


def test_run_unknown_job_is_404():
    service = FakeJobService()
    service.error = AdminJobNotFoundError("找不到這個任務")
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    assert client.post("/api/admin/jobs/999/run").status_code == 404


def test_run_conflict_is_409():
    service = FakeJobService()
    service.error = AdminJobConflictError("這個任務已在排隊或執行中")
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.post("/api/admin/jobs/3/run")

    assert response.status_code == 409
    assert "已在排隊" in response.json()["detail"]


def test_cancel_running_job_reports_request():
    service = FakeJobService()
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.post("/api/admin/jobs/3/cancel")

    assert response.status_code == 200
    assert service.cancelled == [3]


def test_schedule_update_passes_settings():
    service = FakeJobService()
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.patch(
        "/api/admin/jobs/schedules/3",
        json={"enabled": True, "every_minutes": 15},
    )

    assert response.status_code == 200
    # 舊格式仍然可用：kind 預設 interval。
    assert service.schedules[0]["kind"] == "interval"
    assert service.schedules[0]["every_minutes"] == 15
    assert response.json()["schedule"]["enabled"] is True


@pytest.mark.parametrize("every_minutes", [0, 1441])
def test_schedule_rejects_out_of_range(every_minutes):
    service = FakeJobService()
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.patch(
        "/api/admin/jobs/schedules/3",
        json={"enabled": True, "every_minutes": every_minutes},
    )

    assert response.status_code == 422
    assert service.schedules == []


def test_detail_includes_log_tail():
    client = TestClient(build_app(admin=principal()))

    body = client.get("/api/admin/jobs/3").json()

    assert body["id"] == 3
    assert body["log_tail"] == "第一行"


def test_calendar_schedule_is_forwarded_as_recurrence():
    service = FakeJobService()
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.patch(
        "/api/admin/jobs/schedules/3",
        json={
            "enabled": True,
            "kind": "calendar",
            "recurrence": {"months": [11], "days": [1], "hours": [3], "minutes": [0]},
        },
    )

    assert response.status_code == 200
    sent = service.schedules[0]
    assert sent["kind"] == "calendar"
    assert sent["recurrence"] == {
        "months": [11],
        "days": [1],
        "hours": [3],
        "minutes": [0],
    }
    assert sent["every_minutes"] is None
    assert response.json()["schedule"]["kind"] == "calendar"


def test_impossible_calendar_is_422():
    service = FakeJobService()
    service.error = AdminJobValidationError("這個組合永遠不會執行，請調整月或日")
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.patch(
        "/api/admin/jobs/schedules/3",
        json={
            "enabled": True,
            "kind": "calendar",
            "recurrence": {"months": [2], "days": [30], "hours": [3], "minutes": [0]},
        },
    )

    assert response.status_code == 422
    assert "永遠不會執行" in response.json()["detail"]


def test_preview_returns_next_runs():
    service = FakeJobService()
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.post(
        "/api/admin/jobs/schedule-preview",
        json={
            "kind": "calendar",
            "recurrence": {"months": [], "days": [1], "hours": [3], "minutes": [0]},
        },
    )

    assert response.status_code == 200
    assert response.json()["next_runs"] == ["2026-12-01T03:00:00+08:00"]
    assert service.previews[0]["recurrence"] == {
        "months": [],
        "days": [1],
        "hours": [3],
        "minutes": [0],
    }
    assert service.previews[0]["count"] == 3


def test_preview_requires_trusted_origin():
    service = FakeJobService()
    client = TestClient(build_app(service, principal()))

    response = client.post(
        "/api/admin/jobs/schedule-preview",
        json={"kind": "interval", "every_minutes": 5},
    )

    assert response.status_code == 403
    assert service.previews == []


def test_reviewer_cannot_preview():
    client = TestClient(
        build_app(admin=principal(Role.REVIEWER)), headers=ORIGIN
    )

    response = client.post(
        "/api/admin/jobs/schedule-preview",
        json={"kind": "interval", "every_minutes": 5},
    )

    assert response.status_code == 403


# ---- 任務目錄管理 ----


def test_scripts_are_visible_to_every_role():
    for role in Role:
        client = TestClient(build_app(admin=principal(role)))
        response = client.get("/api/admin/jobs/batches")
        assert response.status_code == 200, role


def test_scripts_contract():
    client = TestClient(build_app(admin=principal()))

    body = client.get("/api/admin/jobs/batches").json()

    assert set(body) == {"batches", "problems"}
    assert set(body["batches"][0]) == {
        "module",
        "label",
        "summary",
        "runner",
        "timeout_seconds",
        "estimated_seconds",
        "default_every_minutes",
        "danger",
        "params",
    }


def test_operator_cannot_create_definition():
    # 改目錄等於改系統設定，只有 super_admin（admin:manage）可以。
    service = FakeJobService()
    client = TestClient(build_app(service, principal(Role.OPERATOR)), headers=ORIGIN)

    response = client.post(
        "/api/admin/jobs/definitions",
        json={
                        "script": "scripts.demo_job",
            "params": {"mode": "fail"},
            "label": "重試",
        },
    )

    assert response.status_code == 403
    assert service.definitions_created == []


def test_create_definition_passes_through():
    service = FakeJobService()
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.post(
        "/api/admin/jobs/definitions",
        json={
                        "script": "scripts.demo_job",
            "params": {"mode": "fail"},
            "label": "重試",
            "description": "再跑一次",
            "default_every_minutes": 15,
        },
    )

    assert response.status_code == 200
    sent = service.definitions_created[0]
    # key 由伺服器配發，payload 不帶。
    assert "key" not in sent
    assert sent["params"] == {"mode": "fail"}
    assert sent["default_every_minutes"] == 15
    assert response.json()["key"] == 7


def test_create_definition_conflict_is_409():
    service = FakeJobService()
    service.error = AdminJobConflictError("這個任務 key 已存在")
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.post(
        "/api/admin/jobs/definitions",
        json={
            "key": 3,
            "script": "scripts.demo_job",
            "params": {"mode": "sleep"},
            "label": "重複",
        },
    )

    assert response.status_code == 409


def test_create_definition_unknown_script_is_422():
    service = FakeJobService()
    service.error = AdminJobValidationError("找不到這個腳本或動作")
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.post(
        "/api/admin/jobs/definitions",
        json={
                        "script": "scripts.nope",
            "params": {},
            "label": "壞",
        },
    )

    assert response.status_code == 422


def test_create_definition_ignores_client_key():
    service = FakeJobService()
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.post(
        "/api/admin/jobs/definitions",
        json={
            "key": "client.supplied",
            "script": "scripts.demo_job",
            "label": "用戶自己帶 key",
        },
    )

    assert response.status_code == 200
    assert "key" not in service.definitions_created[0]
    assert response.json()["key"] == 7


def test_update_definition_toggles_enabled():
    service = FakeJobService()
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.patch(
        "/api/admin/jobs/definitions/3", json={"enabled": False}
    )

    assert response.status_code == 200
    assert service.definitions_updated[0]["enabled"] is False
    assert response.json()["enabled"] is False


def test_update_definition_requires_admin_manage():
    service = FakeJobService()
    client = TestClient(build_app(service, principal(Role.REVIEWER)), headers=ORIGIN)

    response = client.patch(
        "/api/admin/jobs/definitions/3", json={"enabled": False}
    )

    assert response.status_code == 403


def test_run_without_worker_is_409():
    service = FakeJobService()
    service.error = AdminJobConflictError("目前沒有在線的 server worker，無法執行")
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.post("/api/admin/jobs/3/run")

    assert response.status_code == 409
    assert "worker" in response.json()["detail"]


# ---- 刪除任務 ----


def test_delete_definition_requires_admin_manage():
    service = FakeJobService()
    client = TestClient(build_app(service, principal(Role.OPERATOR)), headers=ORIGIN)

    response = client.delete("/api/admin/jobs/definitions/3")

    assert response.status_code == 403
    assert service.definitions_deleted == []


def test_delete_definition_returns_success():
    service = FakeJobService()
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.delete("/api/admin/jobs/definitions/3")

    assert response.status_code == 200
    assert response.json() == {"success": True, "message": "已刪除"}
    assert service.definitions_deleted == [3]


def test_delete_definition_conflict_when_running():
    service = FakeJobService()
    service.error = AdminJobConflictError("任務正在排隊或執行中，請先取消")
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.delete("/api/admin/jobs/definitions/3")

    assert response.status_code == 409


def test_delete_definition_unknown_is_404():
    service = FakeJobService()
    service.error = AdminJobNotFoundError("找不到這個任務")
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    assert (
        client.delete("/api/admin/jobs/definitions/999").status_code == 404
    )


def test_delete_definition_requires_trusted_origin():
    service = FakeJobService()
    client = TestClient(build_app(service, principal()))

    assert (
        client.delete("/api/admin/jobs/definitions/3").status_code == 403
    )
    assert service.definitions_deleted == []


# ---- 失敗通知收件人 ----


def test_add_notification_requires_job_run():
    service = FakeJobService()
    client = TestClient(build_app(service, principal(Role.REVIEWER)), headers=ORIGIN)

    response = client.post(
        "/api/admin/jobs/definitions/3/notifications",
        json={"email": "ops@wow.idv.tw"},
    )

    assert response.status_code == 403
    assert service.notifications_changed == []


def test_add_notification_passes_email():
    service = FakeJobService()
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.post(
        "/api/admin/jobs/definitions/3/notifications",
        json={"email": "ops@wow.idv.tw"},
    )

    assert response.status_code == 200
    assert service.notifications_changed == [("add", 3, "ops@wow.idv.tw")]
    assert response.json()["notifications"] == [
        {"email": "ops@wow.idv.tw", "enabled": True}
    ]


def test_add_notification_rejects_bad_email():
    service = FakeJobService()
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.post(
        "/api/admin/jobs/definitions/3/notifications",
        json={"email": "not-an-email"},
    )

    assert response.status_code == 422
    assert service.notifications_changed == []


def test_add_notification_duplicate_is_409():
    service = FakeJobService()
    service.error = AdminJobConflictError("這個任務已經有這個通知信箱")
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.post(
        "/api/admin/jobs/definitions/3/notifications",
        json={"email": "ops@wow.idv.tw"},
    )

    assert response.status_code == 409


def test_toggle_notification():
    service = FakeJobService()
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.patch(
        "/api/admin/jobs/definitions/3/notifications/ops@wow.idv.tw",
        json={"enabled": False},
    )

    assert response.status_code == 200
    assert service.notifications_changed[0][0] == "toggle"
    assert service.notifications_changed[0][3] is False


def test_remove_notification():
    service = FakeJobService()
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.delete(
        "/api/admin/jobs/definitions/3/notifications/ops@wow.idv.tw"
    )

    assert response.status_code == 200
    assert service.notifications_changed[0][0] == "remove"
    assert response.json()["notifications"] == []


def test_notification_requires_trusted_origin():
    service = FakeJobService()
    client = TestClient(build_app(service, principal()))

    response = client.post(
        "/api/admin/jobs/definitions/3/notifications",
        json={"email": "ops@wow.idv.tw"},
    )

    assert response.status_code == 403
    assert service.notifications_changed == []


def test_send_test_notification():
    service = FakeJobService()
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.post(
        "/api/admin/jobs/definitions/3/notifications/test",
        json={"email": "ops@wow.idv.tw"},
    )

    assert response.status_code == 200
    assert response.json()["message"] == "測試信已寄出"
    assert service.notifications_tested == [(3, "ops@wow.idv.tw")]


def test_send_test_notification_requires_job_run():
    service = FakeJobService()
    client = TestClient(build_app(service, principal(Role.REVIEWER)), headers=ORIGIN)

    response = client.post(
        "/api/admin/jobs/definitions/3/notifications/test",
        json={"email": "ops@wow.idv.tw"},
    )

    assert response.status_code == 403
    assert service.notifications_tested == []


def test_send_test_notification_unknown_email_is_404():
    service = FakeJobService()
    service.error = AdminJobNotFoundError("這個信箱不在通知清單裡")
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.post(
        "/api/admin/jobs/definitions/3/notifications/test",
        json={"email": "stranger@wow.idv.tw"},
    )

    assert response.status_code == 404


def test_send_test_notification_smtp_error_is_422():
    service = FakeJobService()
    service.error = AdminJobValidationError("SMTP 尚未設定，無法寄信")
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.post(
        "/api/admin/jobs/definitions/3/notifications/test",
        json={"email": "ops@wow.idv.tw"},
    )

    assert response.status_code == 422


def test_update_notification_settings():
    service = FakeJobService()
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.patch(
        "/api/admin/jobs/definitions/3/notifications",
        json={"alert_cooldown_minutes": 5},
    )

    assert response.status_code == 200
    assert service.notification_settings == [(3, 5)]


def test_update_notification_settings_can_clear():
    service = FakeJobService()
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.patch(
        "/api/admin/jobs/definitions/3/notifications",
        json={"alert_cooldown_minutes": None},
    )

    assert response.status_code == 200
    assert service.notification_settings == [(3, None)]


def test_update_notification_settings_rejects_out_of_range():
    service = FakeJobService()
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.patch(
        "/api/admin/jobs/definitions/3/notifications",
        json={"alert_cooldown_minutes": 1441},
    )

    assert response.status_code == 422
    assert service.notification_settings == []


def test_update_notification_settings_requires_job_run():
    service = FakeJobService()
    client = TestClient(build_app(service, principal(Role.REVIEWER)), headers=ORIGIN)

    response = client.patch(
        "/api/admin/jobs/definitions/3/notifications",
        json={"alert_cooldown_minutes": 5},
    )

    assert response.status_code == 403


# ---- 參數覆寫與接續執行 ----


def test_run_can_override_params_for_one_time():
    service = FakeJobService()
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.post(
        "/api/admin/jobs/3/run", json={"params": {"mode": "long"}}
    )

    assert response.status_code == 200
    assert service.run_params == [{"mode": "long"}]


def test_run_without_body_uses_the_definition_params():
    service = FakeJobService()
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    assert client.post("/api/admin/jobs/3/run").status_code == 200
    assert service.run_params == [None]


def test_set_trigger_requires_admin_manage():
    service = FakeJobService()
    client = TestClient(build_app(service, principal(Role.OPERATOR)), headers=ORIGIN)

    response = client.put(
        "/api/admin/jobs/definitions/3/trigger",
        json={"key": "demo.fail", "condition": "success"},
    )

    assert response.status_code == 403
    assert service.trigger_set == []


def test_set_trigger_passes_through():
    service = FakeJobService()
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.put(
        "/api/admin/jobs/definitions/3/trigger",
        json={"key": 4, "condition": "failure"},
    )

    assert response.status_code == 200
    assert service.trigger_set == [(3, 4, "failure")]


def test_set_trigger_can_be_cleared():
    service = FakeJobService()
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.put(
        "/api/admin/jobs/definitions/3/trigger", json={"key": None}
    )

    assert response.status_code == 200
    assert service.trigger_set == [(3, None, "success")]


def test_set_trigger_rejects_unknown_condition():
    service = FakeJobService()
    client = TestClient(build_app(service, principal()), headers=ORIGIN)

    response = client.put(
        "/api/admin/jobs/definitions/3/trigger",
        json={"key": "demo.fail", "condition": "sometimes"},
    )

    assert response.status_code == 422
    assert service.trigger_set == []
