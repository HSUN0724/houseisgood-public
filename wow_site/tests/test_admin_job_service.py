"""批次任務 service 的測試（不連資料庫）。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from backend.config.settings import Settings
from backend.models.admin_job import AdminJob, AdminJobSchedule, AdminWorker
from backend.services.admin_job_errors import (
    AdminJobConflictError,
    AdminJobNotFoundError,
    AdminJobValidationError,
)
from backend.services.admin_job_service import AdminJobService

UTC = timezone.utc
NOW = datetime(2026, 11, 2, 10, 0, tzinfo=UTC)


def make_job(
    *,
    job_id: int = 1,
    job_key: str = 1,
    status: str = "succeeded",
    started_at: datetime | None = None,
    finished_at: datetime | None = None,
    cancel_requested_at: datetime | None = None,
) -> AdminJob:
    return AdminJob(
        job_id=job_id,
        job_key=job_key,
        status=status,
        runner="server",
        params={},
        requested_at=NOW - timedelta(minutes=5),
        started_at=started_at,
        finished_at=finished_at,
        exit_code=0 if status == "succeeded" else None,
        message=None,
        log_tail="第一行",
        cancel_requested_at=cancel_requested_at,
        worker_id="host:123",
    )


class FakeJobRepository:
    def __init__(self) -> None:
        self.jobs: dict[int, AdminJob] = {}
        self.schedules: dict[str, AdminJobSchedule] = {}
        self.workers: list[AdminWorker] = []
        self.enqueue_result: int | None = 7
        self.cancel_result = "cancelled"
        self.enqueued: list[dict] = []
        self.upserted: list[dict] = []
        self.active_jobs: set[str] = set()
        self.deleted_schedules: list[str] = []

    def enqueue(self, *, job_key, runner, requested_by, params=None, triggered_by=None, chain_depth=0):
        self.enqueued.append(
            {
                "job_key": job_key,
                "runner": runner,
                "requested_by": requested_by,
                "params": params,
                "triggered_by": triggered_by,
                "chain_depth": chain_depth,
            }
        )
        if self.enqueue_result is None:
            return None
        job = make_job(job_id=self.enqueue_result, job_key=job_key, status="pending")
        self.jobs[job.job_id] = job
        return job.job_id

    def get(self, job_id):
        return self.jobs.get(job_id)

    def has_active_job(self, job_key):
        return job_key in self.active_jobs

    def delete_schedule(self, job_key):
        self.deleted_schedules.append(job_key)
        return self.schedules.pop(job_key, None) is not None

    def list_recent(self, limit=20):
        return sorted(
            self.jobs.values(), key=lambda job: job.job_id, reverse=True
        )[:limit]

    def list_schedules(self):
        return list(self.schedules.values())

    def get_schedule(self, key):
        return self.schedules.get(key)

    def upsert_schedule(
        self,
        *,
        job_key,
        enabled,
        kind,
        every_minutes,
        recurrence,
        next_run_at,
        updated_by,
    ):
        self.upserted.append(
            {
                "job_key": job_key,
                "enabled": enabled,
                "kind": kind,
                "every_minutes": every_minutes,
                "recurrence": recurrence,
                "next_run_at": next_run_at,
                "updated_by": updated_by,
            }
        )
        self.schedules[job_key] = AdminJobSchedule(
            job_key=job_key,
            enabled=enabled,
            kind=kind,
            every_minutes=every_minutes,
            recurrence=recurrence,
            next_run_at=next_run_at,
            updated_by=updated_by,
        )

    def cancel(self, job_id):
        job = self.jobs.get(job_id)
        if job is None:
            return "closed"
        if job.status == "pending":
            job.status = "cancelled"
            return "cancelled"
        if job.status == "running":
            job.cancel_requested_at = NOW
            return "requested"
        # 已結束（成功／失敗／取消）都不能再取消。
        return "closed"

    def list_workers(self):
        return self.workers


def definition_row(
    job_key: int,
    *,
    script: str = "scripts.demo_job",
    params: dict | None = None,
    label: str = "示範任務（成功）",
    description: str = "每秒印一行。",
    estimated_seconds: int = 10,
    timeout_seconds: int = 120,
    default_every_minutes: int = 5,
    enabled: bool = True,
) -> SimpleNamespace:
    return SimpleNamespace(
        job_key=job_key,
        script=script,
        params={"mode": "sleep"} if params is None else params,
        label=label,
        description=description,
        runner="server",
        estimated_seconds=estimated_seconds,
        timeout_seconds=timeout_seconds,
        default_every_minutes=default_every_minutes,
        danger=False,
        enabled=enabled,
        alert_cooldown_minutes=None,
    )


class FakeDefinitionRepository:
    def __init__(self, rows: list[SimpleNamespace] | None = None) -> None:
        # 複製一份：DEFAULT_DEFINITIONS 是模組層級物件，直接改會污染其他測試。
        self.rows = {
            row.job_key: SimpleNamespace(**vars(row)) for row in (rows or DEFAULT_DEFINITIONS)
        }
        self.created: list[dict] = []
        self.updated: list[dict] = []
        self.deleted: list[str] = []
        self.edges: dict[str, list[tuple[str, str]]] = {}

    def list_all(self):
        return list(self.rows.values())

    def get(self, job_key):
        return self.rows.get(job_key)

    def create(self, **kwargs) -> int | None:
        new_key = max(self.rows) + 1 if self.rows else 1
        self.created.append(kwargs)
        self.rows[new_key] = definition_row(
            new_key,
            script=kwargs["script"],
            params=kwargs["params"],
            label=kwargs["label"],
            description=kwargs["description"],
            estimated_seconds=kwargs["estimated_seconds"],
            timeout_seconds=kwargs["timeout_seconds"],
            default_every_minutes=kwargs["default_every_minutes"],
        )
        return new_key

    def set_alert_cooldown(self, job_key, minutes) -> bool:
        if job_key not in self.rows:
            return False
        self.rows[job_key].alert_cooldown_minutes = minutes
        return True

    def delete(self, job_key) -> bool:
        if job_key not in self.rows:
            return False
        self.deleted.append(job_key)
        self.rows.pop(job_key)
        return True

    def list_edges(self):
        return [
            SimpleNamespace(from_key=key, to_key=target, condition=condition)
            for key, items in self.edges.items()
            for target, condition in items
        ]

    def next_of(self, job_key):
        return [
            SimpleNamespace(from_key=job_key, to_key=target, condition=condition)
            for target, condition in self.edges.get(job_key, [])
        ]

    def trigger_of(self, job_key):
        for source, items in self.edges.items():
            for target, condition in items:
                if target == job_key:
                    return SimpleNamespace(
                        from_key=source, to_key=target, condition=condition
                    )
        return None

    def set_trigger(self, job_key, source, condition):
        self.edges = {
            key: [edge for edge in items if edge[0] != job_key]
            for key, items in self.edges.items()
        }
        self.edges = {key: items for key, items in self.edges.items() if items}
        if source is not None:
            self.edges.setdefault(source, []).append((job_key, condition))

    def update(self, job_key, **kwargs) -> bool:
        if job_key not in self.rows:
            return False
        self.updated.append({"key": job_key, **kwargs})
        row = self.rows[job_key]
        for name, value in kwargs.items():
            if name != "updated_by" and value is not None:
                setattr(row, name, value)
        return True


DEFAULT_DEFINITIONS = [
    definition_row(1),
    definition_row(2, params={"mode": "fail"}, label="示範任務（失敗）"),
    definition_row(3, params={"mode": "long"}, label="示範任務（長跑）"),
]


class FakeNotificationRepository:
    def __init__(self) -> None:
        # job_key -> {email: enabled}
        self.rows: dict[str, dict[str, bool]] = {}
        self.added: list[dict] = []

    def list_all(self):
        return [
            SimpleNamespace(job_key=key, email=email, enabled=enabled)
            for key, emails in self.rows.items()
            for email, enabled in emails.items()
        ]

    def list_for_job(self, job_key):
        return [
            SimpleNamespace(job_key=job_key, email=email, enabled=enabled)
            for email, enabled in self.rows.get(job_key, {}).items()
        ]

    def add(self, *, job_key, email, created_by):
        bucket = self.rows.setdefault(job_key, {})
        if email in bucket:
            return False
        bucket[email] = True
        self.added.append({"job_key": job_key, "email": email, "created_by": created_by})
        return True

    def set_enabled(self, *, job_key, email, enabled):
        bucket = self.rows.get(job_key, {})
        if email not in bucket:
            return False
        bucket[email] = enabled
        return True

    def delete(self, *, job_key, email):
        return self.rows.get(job_key, {}).pop(email, None) is not None


class FakeMail:
    def __init__(self, *, fail: bool = False) -> None:
        self.sent: list[dict] = []
        self.fail = fail

    def send(self, *, email: str, subject: str, body: str) -> None:
        if self.fail:
            from backend.persistence.mail.base import MailDeliveryError

            raise MailDeliveryError("SMTP 掛了")
        self.sent.append({"email": email, "subject": subject, "body": body})


class FakeAuditRepository:
    def __init__(self) -> None:
        self.added: list = []

    def add(self, entry) -> None:
        self.added.append(entry)


class FakeUnitOfWork:
    def __init__(self) -> None:
        self.commits = 0

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        pass


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None)


@pytest.fixture
def repository() -> FakeJobRepository:
    repo = FakeJobRepository()
    # 預設有一個在線的 server worker，才測得到「排隊」。
    # 心跳必須相對真實時鐘；固定的 NOW 會隨日期變成「離線」。
    online_since = datetime.now(timezone.utc)
    repo.workers = [
        AdminWorker(
            worker_id="host:1",
            runner="server",
            hostname="host",
            pid=1,
            started_at=online_since - timedelta(hours=1),
            last_seen_at=online_since - timedelta(seconds=1),
        )
    ]
    return repo


@pytest.fixture
def definitions() -> FakeDefinitionRepository:
    return FakeDefinitionRepository()


@pytest.fixture
def audits() -> FakeAuditRepository:
    return FakeAuditRepository()


@pytest.fixture
def uow() -> FakeUnitOfWork:
    return FakeUnitOfWork()


@pytest.fixture
def notifications() -> FakeNotificationRepository:
    return FakeNotificationRepository()


@pytest.fixture
def mail() -> FakeMail:
    return FakeMail()


@pytest.fixture
def service(
    repository, definitions, notifications, audits, uow, settings, mail
) -> AdminJobService:
    return AdminJobService(
        repository,
        definitions,
        notifications,
        audits,
        uow,
        settings=settings,
        mail=mail,
    )


# ---- 讀取 ----


def test_overview_lists_catalog_with_default_schedule(service, repository):
    overview = service.overview(now=NOW)

    keys = [job.key for job in overview.jobs]
    assert 1 in keys

    sleep_job = next(job for job in overview.jobs if job.key == 1)
    # 沒有排程設定時：停用、用目錄的預設間隔。
    assert sleep_job.schedule.enabled is False
    assert sleep_job.schedule.every_minutes == 5
    assert sleep_job.schedule.next_run_at is None


def test_overview_marks_workers_online_by_threshold(service, repository, settings):
    repository.workers = [
        AdminWorker(
            worker_id="a",
            runner="server",
            hostname="host",
            pid=1,
            started_at=NOW - timedelta(hours=1),
            last_seen_at=NOW - timedelta(seconds=3),
        ),
        AdminWorker(
            worker_id="b",
            runner="server",
            hostname="host",
            pid=2,
            started_at=NOW - timedelta(hours=1),
            last_seen_at=NOW - timedelta(minutes=10),
        ),
    ]

    overview = service.overview(now=NOW)

    status = {worker.worker_id: worker.online for worker in overview.workers}
    assert status["a"] is True
    assert status["b"] is False


def test_overview_attaches_last_job(service, repository):
    repository.jobs[1] = make_job(
        job_id=1,
        started_at=NOW - timedelta(minutes=4),
        finished_at=NOW - timedelta(minutes=3, seconds=50),
    )

    overview = service.overview(now=NOW)

    sleep_job = next(job for job in overview.jobs if job.key == 1)
    assert sleep_job.last_job is not None
    # 10 秒的任務
    assert sleep_job.last_job.duration_seconds == 10.0


def test_detail_returns_log_tail(service, repository):
    repository.jobs[1] = make_job(job_id=1, started_at=NOW, finished_at=NOW)

    detail = service.detail(1, now=NOW)

    assert detail.log_tail == "第一行"


def test_detail_missing_job_is_not_found(service):
    with pytest.raises(AdminJobNotFoundError):
        service.detail(999)


# ---- 排隊 ----


def test_request_run_enqueues_with_catalog_runner(service, repository, audits, uow):
    job = service.request_run(1, admin_id=42, ip="1.2.3.4")

    assert job.status == "pending"
    assert repository.enqueued == [
        {
            "job_key": 1,
            "runner": "server",
            "requested_by": 42,
            "params": {"mode": "sleep"},
            "triggered_by": None,
            "chain_depth": 0,
        }
    ]
    assert uow.commits == 1
    assert audits.added[0].action == "admin.job.run"
    assert audits.added[0].detail["job_key"] == 1


def test_request_run_rejects_unknown_key(service, repository):
    with pytest.raises(AdminJobNotFoundError):
        service.request_run(98, admin_id=1)

    assert repository.enqueued == []


def test_request_run_conflict_when_already_queued(service, repository):
    repository.enqueue_result = None

    with pytest.raises(AdminJobConflictError):
        service.request_run(1, admin_id=1)


# ---- 取消 ----


def test_cancel_pending_job(service, repository, audits):
    repository.jobs[1] = make_job(job_id=1, status="pending")

    job = service.cancel(1, admin_id=1)

    assert job.status == "cancelled"
    assert audits.added[0].action == "admin.job.cancel"


def test_cancel_running_job_only_requests(service, repository):
    repository.jobs[1] = make_job(job_id=1, status="running", started_at=NOW)

    job = service.cancel(1, admin_id=1)

    assert job.status == "running"
    assert job.cancel_requested is True


def test_cancel_finished_job_conflicts(service, repository):
    repository.jobs[1] = make_job(job_id=1, status="succeeded")

    with pytest.raises(AdminJobConflictError):
        service.cancel(1, admin_id=1)


def test_cancel_missing_job_is_not_found(service):
    with pytest.raises(AdminJobNotFoundError):
        service.cancel(999, admin_id=1)


# ---- 排程 ----


def test_enable_interval_schedule_starts_after_one_interval(service, repository, audits):
    definition = service.update_schedule(
        1,
        enabled=True,
        kind="interval",
        every_minutes=15,
        recurrence=None,
        admin_id=7,
        now=NOW,
    )

    assert definition.schedule.enabled is True
    assert definition.schedule.kind == "interval"
    assert definition.schedule.every_minutes == 15
    # 間隔模式：下一次是「現在 + 15 分鐘」，不是現在（否則會立刻跑一次）。
    assert repository.upserted[0]["next_run_at"] == NOW + timedelta(minutes=15)
    assert audits.added[0].action == "admin.job.schedule"


def test_calendar_schedule_stores_recurrence_and_next_run(service, repository):
    definition = service.update_schedule(
        1,
        enabled=True,
        kind="calendar",
        every_minutes=None,
        recurrence={"months": [], "days": [1], "hours": [3], "minutes": [0]},
        admin_id=7,
        now=NOW,
    )

    assert definition.schedule.kind == "calendar"
    assert definition.schedule.every_minutes is None
    assert definition.schedule.recurrence is not None
    assert definition.schedule.recurrence.days == [1]

    stored = repository.upserted[0]
    assert stored["kind"] == "calendar"
    assert stored["every_minutes"] is None
    # 2026-11-02 10:00 UTC = 台北 18:00，下一次「每月 1 日 03:00」是 12/1。
    assert stored["next_run_at"] == datetime(2026, 11, 30, 19, 0, tzinfo=UTC)


def test_calendar_schedule_requires_times(service):
    with pytest.raises(AdminJobValidationError):
        service.update_schedule(
            1,
            enabled=True,
            kind="calendar",
            every_minutes=None,
            recurrence={"months": [], "days": [], "hours": [], "minutes": []},
            admin_id=7,
            now=NOW,
        )


def test_impossible_calendar_is_rejected(service):
    # 2 月 30 日永遠不會出現。
    with pytest.raises(AdminJobValidationError):
        service.update_schedule(
            1,
            enabled=True,
            kind="calendar",
            every_minutes=None,
            recurrence={"months": [2], "days": [30], "hours": [3], "minutes": [0]},
            admin_id=7,
            now=NOW,
        )


def test_interval_without_minutes_is_rejected(service):
    with pytest.raises(AdminJobValidationError):
        service.update_schedule(
            1,
            enabled=True,
            kind="interval",
            every_minutes=None,
            recurrence=None,
            admin_id=7,
            now=NOW,
        )


def test_disable_schedule_clears_next_run(service, repository):
    repository.schedules[1] = AdminJobSchedule(
        job_key=1,
        enabled=True,
        kind="interval",
        every_minutes=15,
        next_run_at=NOW,
    )

    service.update_schedule(
        1,
        enabled=False,
        kind="interval",
        every_minutes=15,
        recurrence=None,
        admin_id=7,
        now=NOW,
    )

    assert repository.upserted[0]["next_run_at"] is None


def test_schedule_change_is_audited_with_before(service, repository, audits):
    repository.schedules[1] = AdminJobSchedule(
        job_key=1,
        enabled=True,
        kind="interval",
        every_minutes=30,
        next_run_at=NOW,
    )

    service.update_schedule(
        1,
        enabled=True,
        kind="calendar",
        every_minutes=None,
        recurrence={"months": [], "days": [], "hours": [9], "minutes": [0]},
        admin_id=7,
        now=NOW,
    )

    detail = audits.added[0].detail
    assert detail["kind"] == "calendar"
    assert detail["recurrence"]["hours"] == [9]
    assert detail["before"] == {
        "enabled": True,
        "kind": "interval",
        "every_minutes": 30,
        "recurrence": None,
    }


def test_schedule_unknown_key_is_not_found(service):
    with pytest.raises(AdminJobNotFoundError):
        service.update_schedule(
            "nope",
            enabled=True,
            kind="interval",
            every_minutes=5,
            recurrence=None,
            admin_id=1,
        )


# ---- 預覽 ----


def test_preview_interval_counts_forward(service):
    preview = service.preview_schedule(
        kind="interval", every_minutes=10, recurrence=None, count=3, now=NOW
    )

    assert preview.warning is None
    assert preview.next_runs == [
        NOW + timedelta(minutes=10),
        NOW + timedelta(minutes=20),
        NOW + timedelta(minutes=30),
    ]


def test_preview_calendar_returns_next_three(service):
    preview = service.preview_schedule(
        kind="calendar",
        every_minutes=None,
        recurrence={"months": [], "days": [], "hours": [3], "minutes": [0]},
        count=2,
        now=NOW,
    )

    assert preview.warning is None
    assert len(preview.next_runs) == 2
    # 台北時間 03:00 → UTC 19:00
    assert preview.next_runs[0].astimezone(UTC).hour == 19


def test_preview_never_reports_impossible_rules(service):
    preview = service.preview_schedule(
        kind="calendar",
        every_minutes=None,
        recurrence={"months": [2], "days": [30], "hours": [3], "minutes": [0]},
        now=NOW,
    )

    assert preview.next_runs == []
    assert preview.warning is not None


def test_preview_bad_input_returns_warning(service):
    preview = service.preview_schedule(
        kind="calendar",
        every_minutes=None,
        recurrence={"hours": [], "minutes": []},
        now=NOW,
    )

    assert preview.next_runs == []
    assert "小時" in (preview.warning or "")


# ---- 沒有 worker 不能執行 ----


def test_request_run_requires_online_worker(service, repository):
    # 心跳停在十分鐘前 → 視為離線。這裡用真實時鐘，worker 的離線判斷也是。
    heartbeat = datetime.now(timezone.utc) - timedelta(minutes=10)
    repository.workers = [
        AdminWorker(
            worker_id="host:1",
            runner="server",
            hostname="host",
            pid=1,
            started_at=heartbeat - timedelta(hours=1),
            last_seen_at=heartbeat,
        )
    ]

    with pytest.raises(AdminJobConflictError) as error:
        service.request_run(1, admin_id=1)

    assert "沒有在線的 server worker" in str(error.value)
    assert repository.enqueued == []


def test_request_run_requires_worker_of_matching_runner(service, repository):
    # 只有 windows worker 在線，server 任務仍然不能跑。
    online_since = datetime.now(timezone.utc)
    repository.workers = [
        AdminWorker(
            worker_id="win:1",
            runner="windows",
            hostname="win",
            pid=1,
            started_at=online_since - timedelta(hours=1),
            last_seen_at=online_since,
        )
    ]

    with pytest.raises(AdminJobConflictError):
        service.request_run(1, admin_id=1)


def test_request_run_rejects_disabled_job(service, definitions):
    definitions.rows[1] = definition_row(1, enabled=False)

    with pytest.raises(AdminJobConflictError) as error:
        service.request_run(1, admin_id=1)

    assert "已停用" in str(error.value)


# ---- 任務目錄 ----


def test_list_batches_exposes_headers(service):
    batches = service.list_batches()

    demo = next(item for item in batches.batches if item.module == "scripts.demo_job")
    assert demo.runner == "server"
    assert [(param.name, param.type) for param in demo.params] == [("mode", "choice")]
    assert demo.params[0].choices == ["sleep", "fail", "long"]


def test_create_definition_uses_script_runner_and_caps_timeout(
    service, definitions, audits
):
    created = service.create_definition(
        script="scripts.demo_job",
        params={"mode": "fail"},
        label="重試失敗",
        description="",
        estimated_seconds=2,
        timeout_seconds=99999,
        default_every_minutes=15,
        admin_id=1,
        now=NOW,
    )

    # key 由資料庫配發（假的 repo 回 max+1）。
    assert created.key == 4
    assert created.enabled is True
    assert created.script == "scripts.demo_job"
    assert created.params == {"mode": "fail"}
    # runner 與逾時上限都來自程式碼白名單，後台不能自己指定。
    assert definitions.created[0]["runner"] == "server"
    assert definitions.created[0]["timeout_seconds"] == 180
    assert audits.added[0].action == "admin.job.definition.create"


def test_create_definition_rejects_unknown_params(service):
    with pytest.raises(AdminJobValidationError):
        service.create_definition(
            script="scripts.demo_job",
            params={"mode": "rm-rf"},
            label="壞",
            description="",
            estimated_seconds=1,
            timeout_seconds=10,
            default_every_minutes=60,
            admin_id=1,
        )


def test_create_definition_assigns_next_key(service, definitions):
    created = service.create_definition(
        script="scripts.demo_job",
        params={"mode": "sleep"},
        label="第二個",
        description="",
        estimated_seconds=10,
        timeout_seconds=120,
        default_every_minutes=60,
        admin_id=1,
    )

    assert created.key == 4
    assert definitions.rows[4].label == "第二個"


def test_update_definition_can_disable(service, definitions, audits):
    updated = service.update_definition(
        1, enabled=False, admin_id=1, now=NOW
    )

    assert updated.enabled is False
    assert definitions.updated[0]["enabled"] is False
    assert audits.added[0].action == "admin.job.definition.update"
    assert audits.added[0].detail["after"]["enabled"] is False


def test_update_definition_rejects_timeout_over_cap(service):
    with pytest.raises(AdminJobValidationError) as error:
        service.update_definition(1, timeout_seconds=9999, admin_id=1)

    assert "不可超過" in str(error.value)


def test_update_definition_missing_key(service):
    with pytest.raises(AdminJobNotFoundError):
        service.update_definition("nope", label="x", admin_id=1)


# ---- 刪除任務 ----


def test_delete_definition_removes_schedule_and_audits(service, repository, definitions, audits):
    repository.schedules[1] = AdminJobSchedule(
        job_key=1,
        enabled=True,
        kind="interval",
        every_minutes=15,
        next_run_at=NOW,
    )

    service.delete_definition(1, admin_id=7)

    assert definitions.deleted == [1]
    assert repository.deleted_schedules == [1]
    assert 1 not in definitions.rows
    assert audits.added[0].action == "admin.job.definition.delete"
    assert audits.added[0].detail["schedule"]["every_minutes"] == 15


def test_delete_definition_rejects_active_job(service, repository, definitions):
    repository.active_jobs = {1}

    with pytest.raises(AdminJobConflictError) as error:
        service.delete_definition(1, admin_id=7)

    assert "執行中" in str(error.value)
    assert definitions.deleted == []


def test_delete_definition_missing_key(service):
    with pytest.raises(AdminJobNotFoundError):
        service.delete_definition("nope", admin_id=7)


# ---- 失敗通知 ----


def test_overview_includes_notifications(service, notifications):
    notifications.rows[1] = {"ops@wow.idv.tw": True, "off@wow.idv.tw": False}

    overview = service.overview(now=NOW)

    job = next(item for item in overview.jobs if item.key == 1)
    assert [(n.email, n.enabled) for n in job.notifications] == [
        ("ops@wow.idv.tw", True),
        ("off@wow.idv.tw", False),
    ]


def test_add_notification_normalizes_and_audits(service, notifications, audits):
    result = service.add_notification(
        1, email=" OPS@WOW.idv.tw ", admin_id=7, now=NOW
    )

    assert notifications.rows[1] == {"ops@wow.idv.tw": True}
    assert [n.email for n in result.notifications] == ["ops@wow.idv.tw"]
    assert audits.added[0].action == "admin.job.notification.add"


def test_add_notification_duplicate_conflicts(service, notifications):
    notifications.rows[1] = {"ops@wow.idv.tw": True}

    with pytest.raises(AdminJobConflictError):
        service.add_notification(1, email="ops@wow.idv.tw", admin_id=7)


def test_add_notification_unknown_job(service):
    with pytest.raises(AdminJobNotFoundError):
        service.add_notification("nope", email="a@wow.idv.tw", admin_id=7)


def test_toggle_notification(service, notifications, audits):
    notifications.rows[1] = {"ops@wow.idv.tw": True}

    result = service.set_notification_enabled(
        1, email="ops@wow.idv.tw", enabled=False, admin_id=7, now=NOW
    )

    assert notifications.rows[1] == {"ops@wow.idv.tw": False}
    assert result.notifications[0].enabled is False
    assert audits.added[0].action == "admin.job.notification.toggle"


def test_toggle_missing_notification_is_404(service):
    with pytest.raises(AdminJobNotFoundError):
        service.set_notification_enabled(
            1, email="nobody@wow.idv.tw", enabled=True, admin_id=7
        )


def test_remove_notification(service, notifications, audits):
    notifications.rows[1] = {"ops@wow.idv.tw": True}

    service.remove_notification(1, email="ops@wow.idv.tw", admin_id=7, now=NOW)

    assert notifications.rows.get(1, {}) == {}
    assert audits.added[0].action == "admin.job.notification.remove"


def test_remove_missing_notification_is_404(service):
    with pytest.raises(AdminJobNotFoundError):
        service.remove_notification(
            1, email="nobody@wow.idv.tw", admin_id=7
        )


def test_overview_reports_smtp_not_configured(service, settings):
    overview = service.overview(now=NOW)

    # 測試用的 Settings 沒有 SMTP_HOST，畫面要提醒寄不出去。
    assert overview.smtp_configured is False


# ---- 測試通知 ----


def test_send_test_notification(service, notifications, mail, audits, settings):
    notifications.rows[1] = {"ops@wow.idv.tw": True}
    settings.smtp_host = "smtp.example.com"
    settings.smtp_from_email = "service@example.com"

    service.send_test_notification(1, email="OPS@wow.idv.tw", admin_id=7)

    assert len(mail.sent) == 1
    assert mail.sent[0]["email"] == "ops@wow.idv.tw"
    assert "測試通知" in mail.sent[0]["subject"]
    assert audits.added[0].action == "admin.job.notification.test"


def test_send_test_notification_rejects_unknown_email(service, notifications):
    notifications.rows[1] = {"ops@wow.idv.tw": True}

    with pytest.raises(AdminJobNotFoundError):
        service.send_test_notification(
            1, email="stranger@wow.idv.tw", admin_id=7
        )


def test_send_test_notification_requires_smtp(service, notifications, settings):
    notifications.rows[1] = {"ops@wow.idv.tw": True}
    settings.smtp_host = ""

    with pytest.raises(AdminJobValidationError) as error:
        service.send_test_notification(1, email="ops@wow.idv.tw", admin_id=7)

    assert "SMTP" in str(error.value)


def test_send_test_notification_reports_delivery_error(
    service, notifications, mail, settings
):
    notifications.rows[1] = {"ops@wow.idv.tw": True}
    settings.smtp_host = "smtp.example.com"
    settings.smtp_from_email = "service@example.com"
    mail.fail = True

    with pytest.raises(AdminJobValidationError) as error:
        service.send_test_notification(1, email="ops@wow.idv.tw", admin_id=7)

    assert "寄送失敗" in str(error.value)


# ---- 通知設定（冷卻） ----


def test_update_notification_settings_sets_override(service, definitions, audits):
    result = service.update_notification_settings(
        1, alert_cooldown_minutes=5, admin_id=7, now=NOW
    )

    assert result.alert_cooldown_minutes == 5
    assert definitions.rows[1].alert_cooldown_minutes == 5
    assert audits.added[0].action == "admin.job.notification.settings"


def test_update_notification_settings_can_clear(service, definitions):
    definitions.rows[1].alert_cooldown_minutes = 5

    result = service.update_notification_settings(
        1, alert_cooldown_minutes=None, admin_id=7, now=NOW
    )

    assert result.alert_cooldown_minutes is None


def test_update_notification_settings_rejects_out_of_range(service):
    with pytest.raises(AdminJobValidationError):
        service.update_notification_settings(
            1, alert_cooldown_minutes=1441, admin_id=7
        )


def test_update_notification_settings_unknown_job(service):
    with pytest.raises(AdminJobNotFoundError):
        service.update_notification_settings(
            "nope", alert_cooldown_minutes=5, admin_id=7
        )


def test_job_info_carries_alert_result(service, repository):
    repository.jobs[21] = make_job(
        job_id=21, status="failed", started_at=NOW, finished_at=NOW
    )
    repository.jobs[21].alert_sent_at = NOW
    repository.jobs[21].alert_error = None

    detail = service.detail(21, now=NOW)

    assert detail.alert_sent_at == NOW
    assert detail.alert_error is None


# ---- 前置任務 ----


def test_set_trigger_stores_single_source_and_audits(service, definitions, audits):
    updated = service.set_trigger(
        2, source=1, condition="success", admin_id=1, now=NOW
    )

    assert updated.trigger is not None
    assert updated.trigger.key == 1
    assert updated.trigger.condition == "success"
    assert audits.added[0].action == "admin.job.definition.trigger"
    assert audits.added[0].detail["after"] == {
        "key": 1,
        "condition": "success",
    }


def test_set_trigger_can_be_cleared(service, definitions, audits):
    service.set_trigger(2, source=1, admin_id=1, now=NOW)
    cleared = service.set_trigger(2, source=None, admin_id=1, now=NOW)

    assert cleared.trigger is None
    assert definitions.trigger_of(2) is None
    assert audits.added[-1].detail["after"] is None


def test_set_trigger_rejects_self_reference(service):
    with pytest.raises(AdminJobValidationError) as error:
        service.set_trigger(1, source=1, admin_id=1)

    assert "自己" in str(error.value)


def test_set_trigger_rejects_unknown_source(service):
    with pytest.raises(AdminJobValidationError) as error:
        service.set_trigger(1, source="nope", admin_id=1)

    assert "找不到前置任務" in str(error.value)


def test_set_trigger_rejects_cycles(service, definitions):
    service.set_trigger(2, source=1, admin_id=1)

    with pytest.raises(AdminJobValidationError) as error:
        service.set_trigger(1, source=2, admin_id=1)

    assert "循環" in str(error.value)
    assert definitions.trigger_of(1) is None


def test_one_source_can_trigger_many_jobs(service, definitions):
    service.set_trigger(2, source=1, admin_id=1)
    service.set_trigger(3, source=1, admin_id=1)

    assert len(definitions.next_of(1)) == 2
    assert definitions.trigger_of(2).from_key == 1
    assert definitions.trigger_of(3).from_key == 1


def test_request_run_uses_definition_snapshot_by_default(service, repository):
    service.request_run(1, admin_id=1)

    assert repository.enqueued[0]["params"] == {"mode": "sleep"}


def test_request_run_accepts_one_off_params(service, repository):
    service.request_run(1, admin_id=1, params={"mode": "long"})

    assert repository.enqueued[0]["params"] == {"mode": "long"}


def test_request_run_rejects_bad_override(service, repository):
    with pytest.raises(AdminJobValidationError):
        service.request_run(1, admin_id=1, params={"mode": "nope"})

    assert repository.enqueued == []


def test_request_run_refuses_when_header_changed(service, definitions, repository):
    definitions.rows[1].params = {"mode": "removed-mode"}

    with pytest.raises(AdminJobConflictError) as error:
        service.request_run(1, admin_id=1)

    assert "重新儲存" in str(error.value)
    assert repository.enqueued == []
