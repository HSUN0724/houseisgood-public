"""worker 一次 tick 的行為（不連資料庫）。

真正的子行程執行在 `tests/test_admin_job_runner.py` 測；這裡只確認
「排程換算、領取、狀態寫回、收屍」這些決策。
"""

from __future__ import annotations

import pytest

from types import SimpleNamespace

from backend.config.settings import Settings
from backend.jobs import worker as worker_module
from backend.jobs.runner import JobOutcome
from backend.jobs.worker import JobWorker
from backend.repositories.admin_job_repository import ClaimedJob


class FakeJobRepository:
    def __init__(self) -> None:
        self.due: list[str] = []
        self.advanced: list[str] = []
        self.enqueued: list[str] = []
        self.claimed: ClaimedJob | None = None
        self.finished: list[dict] = []
        self.logs: list[str] = []
        self.heartbeats = 0
        self.orphaned = 0
        self.purged = 0
        self.cancel_flag = False
        self.alerts: list[dict] = []

    def heartbeat(self, **kwargs):
        self.heartbeats += 1

    def fail_orphaned(self, *, offline_seconds):
        return self.orphaned

    def purge_finished(self, *, retention_days):
        return self.purged

    def due_schedules(self):
        return list(self.due)

    def advance_schedule(self, key, *, now):
        self.advanced.append(key)

    def enqueue(self, *, job_key, runner, requested_by, params=None, triggered_by=None, chain_depth=0):
        self.enqueued.append(job_key)
        return len(self.enqueued)

    def claim_pending(self, *, runner, worker_id):
        return self.claimed

    def mark_finished(self, job_id, *, status, exit_code, message, log_tail):
        self.finished.append(
            {
                "job_id": job_id,
                "status": status,
                "exit_code": exit_code,
                "message": message,
                "log_tail": log_tail,
            }
        )

    def set_log_tail(self, job_id, text):
        self.logs.append(text)

    def mark_alert(self, job_id, *, sent_at, error=None):
        self.alerts.append({"job_id": job_id, "sent_at": sent_at, "error": error})

    def cancel_requested(self, job_id):
        return self.cancel_flag


def definition_row(job_key: str, *, params: dict | None = None) -> SimpleNamespace:
    return SimpleNamespace(
        job_key=job_key,
        script="scripts.demo_job",
        params={"mode": "sleep"} if params is None else params,
        label=job_key,
        description="",
        runner="server",
        estimated_seconds=10,
        timeout_seconds=120,
        default_every_minutes=5,
        danger=False,
        enabled=True,
    )


class FakeDefinitionRepository:
    def __init__(self) -> None:
        self.rows = {
            "demo.sleep": definition_row("demo.sleep"),
            "demo.fail": definition_row("demo.fail", params={"mode": "fail"}),
            "demo.long": definition_row("demo.long", params={"mode": "long"}),
        }

    def list_all(self):
        return list(self.rows.values())

    def next_of(self, job_key):
        return []


class FakeNotificationRepository:
    def __init__(self, emails: list[str] | None = None) -> None:
        self.emails = emails or []
        self.calls: list[str] = []

    def enabled_emails(self, job_key: str) -> list[str]:
        self.calls.append(job_key)
        return list(self.emails)


class FakeMail:
    def __init__(self, *, fail: bool = False) -> None:
        self.sent: list[dict] = []
        self.fail = fail

    def send(self, *, email: str, subject: str, body: str) -> None:
        if self.fail:
            raise RuntimeError("SMTP 掛了")
        self.sent.append({"email": email, "subject": subject, "body": body})


class FakeSession:
    def __init__(self) -> None:
        self.commits = 0

    def commit(self) -> None:
        self.commits += 1


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None)


@pytest.fixture
def session() -> FakeSession:
    return FakeSession()


@pytest.fixture
def repository() -> FakeJobRepository:
    return FakeJobRepository()


def build(
    session, repository, settings, definitions=None, notifications=None, mail=None
) -> JobWorker:
    return JobWorker(
        session,
        runner="server",
        worker_id="test:1",
        settings=settings,
        repository=repository,
        definitions=definitions or FakeDefinitionRepository(),
        notifications=notifications or FakeNotificationRepository(),
        mail=mail or FakeMail(),
    )


def test_tick_without_work_only_heartbeats(session, repository, settings):
    result = build(session, repository, settings).tick()

    assert repository.heartbeats == 1
    assert result.job_id is None
    assert result.outcome is None
    assert session.commits >= 1


def test_tick_reports_orphans_and_purges(session, repository, settings):
    repository.orphaned = 2
    repository.purged = 5

    result = build(session, repository, settings).tick()

    assert result.orphaned == 2
    assert result.purged == 5


def test_due_schedule_is_advanced_and_enqueued(session, repository, settings):
    repository.due = ["demo.sleep"]

    result = build(session, repository, settings).tick()

    assert repository.advanced == ["demo.sleep"]
    assert repository.enqueued == ["demo.sleep"]
    assert result.enqueued == ["demo.sleep"]


def test_due_schedule_with_integer_key_reports_strings(session, repository, settings):
    # 正式環境的 job_key 是資料表主鍵（int）；`scripts/admin_job_worker._report`
    # 會直接 "、".join(result.enqueued)，混進 int 就整個 tick 的摘要都印不出來。
    class IntegerKeyDefinitions:
        rows = {8: definition_row(8)}

        def list_all(self):
            return list(self.rows.values())

        def next_of(self, job_key):
            return []

    repository.due = [8]

    result = build(
        session, repository, settings, definitions=IntegerKeyDefinitions()
    ).tick()

    assert result.enqueued == ["8"]
    assert "、".join(result.enqueued) == "8"


def test_due_schedule_for_other_runner_advances_but_does_not_enqueue(
    session, repository, settings
):
    # windows 的任務要留給 windows 的 worker 領；server 只負責推進排程時間，
    # 否則這一列會一直被撿到卻永遠不會被執行。
    repository.due = ["demo.sleep"]

    worker = JobWorker(
        session,
        runner="windows",
        worker_id="test:1",
        settings=settings,
        repository=repository,
        definitions=FakeDefinitionRepository(),
    )
    result = worker.tick()

    assert repository.advanced == ["demo.sleep"]
    assert repository.enqueued == []
    assert result.enqueued == []


def test_due_schedule_for_removed_job_is_advanced_only(session, repository, settings):
    repository.due = ["removed.job"]

    build(session, repository, settings).tick()

    # 一定要推進，否則這一列每個 tick 都會被撿到。
    assert repository.advanced == ["removed.job"]
    assert repository.enqueued == []


def test_claimed_job_runs_and_result_is_written_back(
    session, repository, settings, monkeypatch
):
    repository.claimed = ClaimedJob(job_id=9, job_key="demo.sleep", runner="server")

    class FakeRunner:
        def __init__(self, definition, **kwargs):
            self.definition = definition

        def run(self):
            return JobOutcome("succeeded", 0, None, "完成")

    monkeypatch.setattr(worker_module, "JobRunner", FakeRunner)

    result = build(session, repository, settings).tick()

    assert result.job_id == 9
    assert repository.finished == [
        {
            "job_id": 9,
            "status": "succeeded",
            "exit_code": 0,
            "message": None,
            "log_tail": "完成",
        }
    ]


def test_claimed_job_with_unknown_key_fails(session, repository, settings, monkeypatch):
    repository.claimed = ClaimedJob(job_id=9, job_key="removed.job", runner="server")

    class ExplodingRunner:  # pragma: no cover - 不該被建立
        def __init__(self, *args, **kwargs):
            raise AssertionError("目錄裡沒有的任務不可以執行")

    monkeypatch.setattr(worker_module, "JobRunner", ExplodingRunner)

    result = build(session, repository, settings).tick()

    assert result.outcome is not None
    assert result.outcome.status == "failed"
    assert repository.finished[0]["status"] == "failed"


def test_cancel_check_closes_its_transaction(session, repository, settings):
    worker = build(session, repository, settings)
    before = session.commits

    assert worker._cancel_requested(1) is False
    # 每 2 秒讀一次取消旗標；commit 掉才不會留下 idle in transaction。
    assert session.commits == before + 1


def test_disabled_definition_is_advanced_but_not_enqueued(session, repository, settings):
    definitions = FakeDefinitionRepository()
    definitions.rows["demo.sleep"].enabled = False
    repository.due = ["demo.sleep"]

    result = build(session, repository, settings, definitions).tick()

    # 排程照樣往前推，否則停用中的任務會每輪都被撿到。
    assert repository.advanced == ["demo.sleep"]
    assert repository.enqueued == []
    assert result.enqueued == []


# ---- 失敗通知 ----


def make_failed_worker(session, repository, settings, *, emails, mail=None):
    repository.claimed = ClaimedJob(job_id=9, job_key="demo.fail", runner="server")
    notifications = FakeNotificationRepository(emails)
    worker = build(
        session,
        repository,
        settings,
        notifications=notifications,
        mail=mail or FakeMail(),
    )
    return worker, notifications


def fake_runner(monkeypatch, outcome):
    class Runner:
        def __init__(self, definition, **kwargs):
            self.definition = definition

        def run(self):
            return outcome

    monkeypatch.setattr(worker_module, "JobRunner", Runner)


def test_failed_job_notifies_every_recipient(session, repository, settings, monkeypatch):
    fake_runner(monkeypatch, JobOutcome("failed", 3, "exit code 3", "boom"))
    worker, notifications = make_failed_worker(
        session, repository, settings, emails=["a@x.tw", "b@x.tw"]
    )

    worker.tick()

    assert notifications.calls == ["demo.fail"]
    assert [item["email"] for item in worker.mail.sent] == ["a@x.tw", "b@x.tw"]
    assert "[WOW] 批次任務失敗" in worker.mail.sent[0]["subject"]
    assert "boom" in worker.mail.sent[0]["body"]
    assert "/admin/jobs" in worker.mail.sent[0]["body"]


def test_successful_job_does_not_notify(session, repository, settings, monkeypatch):
    fake_runner(monkeypatch, JobOutcome("succeeded", 0, None, "ok"))
    worker, _ = make_failed_worker(
        session, repository, settings, emails=["a@x.tw"]
    )

    worker.tick()

    assert worker.mail.sent == []


def test_no_recipients_means_no_mail(session, repository, settings, monkeypatch):
    fake_runner(monkeypatch, JobOutcome("failed", 1, "exit code 1", ""))
    worker, notifications = make_failed_worker(session, repository, settings, emails=[])

    worker.tick()

    assert notifications.calls == ["demo.fail"]
    assert worker.mail.sent == []


def test_cooldown_skips_second_failure(session, repository, settings, monkeypatch):
    fake_runner(monkeypatch, JobOutcome("failed", 1, "exit code 1", ""))
    worker, _ = make_failed_worker(
        session, repository, settings, emails=["a@x.tw"]
    )

    worker.tick()
    repository.claimed = ClaimedJob(job_id=10, job_key="demo.fail", runner="server")
    worker.tick()

    # 30 分鐘內只寄一封。
    assert len(worker.mail.sent) == 1


def test_mail_failure_does_not_break_the_job(session, repository, settings, monkeypatch):
    fake_runner(monkeypatch, JobOutcome("failed", 2, "exit code 2", ""))
    worker, _ = make_failed_worker(
        session, repository, settings, emails=["a@x.tw"], mail=FakeMail(fail=True)
    )

    result = worker.tick()

    # 任務仍然完成（標成失敗），寄信錯誤只記 log。
    assert result.outcome is not None
    assert result.outcome.status == "failed"
    assert repository.finished[0]["status"] == "failed"
    assert worker.mail.sent == []


def test_alert_result_is_recorded_on_success(session, repository, settings, monkeypatch):
    fake_runner(monkeypatch, JobOutcome("failed", 3, "exit code 3", "boom"))
    worker, _ = make_failed_worker(session, repository, settings, emails=["a@x.tw"])

    worker.tick()

    assert repository.alerts[-1]["sent_at"] is not None
    assert repository.alerts[-1]["error"] is None


def test_alert_error_is_recorded_when_delivery_fails(
    session, repository, settings, monkeypatch
):
    fake_runner(monkeypatch, JobOutcome("failed", 2, "exit code 2", ""))
    worker, _ = make_failed_worker(
        session, repository, settings, emails=["a@x.tw"], mail=FakeMail(fail=True)
    )

    worker.tick()

    assert repository.alerts[-1]["sent_at"] is None
    assert "SMTP 掛了" in repository.alerts[-1]["error"]


def test_per_job_cooldown_overrides_global(session, repository, settings, monkeypatch):
    fake_runner(monkeypatch, JobOutcome("failed", 1, "exit code 1", ""))
    definitions = FakeDefinitionRepository()
    # 這個任務自己設成 0 分鐘 → 每次失敗都寄。
    definitions.rows["demo.fail"].alert_cooldown_minutes = 0

    worker = build(
        session,
        repository,
        settings,
        definitions=definitions,
        notifications=FakeNotificationRepository(["a@x.tw"]),
    )
    repository.claimed = ClaimedJob(job_id=9, job_key="demo.fail", runner="server")

    worker.tick()
    repository.claimed = ClaimedJob(job_id=10, job_key="demo.fail", runner="server")
    worker.tick()

    assert len(worker.mail.sent) == 2


# ---- 降頻 ----


class FakeClock:
    def __init__(self) -> None:
        self.value = 1000.0

    def __call__(self) -> float:
        return self.value

    def advance(self, seconds: float) -> None:
        self.value += seconds


def test_heartbeat_is_throttled(session, repository, settings):
    clock = FakeClock()
    worker = build(session, repository, settings)
    worker._clock = clock

    worker.tick()
    assert repository.heartbeats == 1

    # 下一輪（5 秒後）還不到 30 秒，不該再寫心跳。
    clock.advance(5)
    worker.tick()
    assert repository.heartbeats == 1

    clock.advance(26)
    worker.tick()
    assert repository.heartbeats == 2


def test_reap_and_purge_are_throttled(session, repository, settings):
    clock = FakeClock()
    calls = {"reap": 0, "purge": 0}

    original_reap = repository.fail_orphaned
    original_purge = repository.purge_finished

    def reap(*, offline_seconds):
        calls["reap"] += 1
        return original_reap(offline_seconds=offline_seconds)

    def purge(*, retention_days):
        calls["purge"] += 1
        return original_purge(retention_days=retention_days)

    repository.fail_orphaned = reap
    repository.purge_finished = purge

    worker = build(session, repository, settings)
    worker._clock = clock

    worker.tick()
    assert calls == {"reap": 1, "purge": 1}

    # 5 秒後：排程照做，但收屍（60 秒）與清除（1 小時）都還不到。
    clock.advance(5)
    worker.tick()
    assert calls == {"reap": 1, "purge": 1}

    clock.advance(60)
    worker.tick()
    assert calls == {"reap": 2, "purge": 1}

    clock.advance(3600)
    worker.tick()
    assert calls == {"reap": 3, "purge": 2}


def test_enqueue_still_runs_every_tick(session, repository, settings):
    clock = FakeClock()
    repository.due = ["demo.sleep"]
    worker = build(session, repository, settings)
    worker._clock = clock

    worker.tick()
    worker.tick()
    worker.tick()

    # 排程與領任務不受降頻影響。
    assert len(repository.enqueued) == 3
