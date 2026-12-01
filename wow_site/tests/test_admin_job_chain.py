"""接續執行（A 完成 → 排入 B）的決策；不動資料庫、不啟子行程。"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from backend.config.settings import Settings
from backend.jobs import worker as worker_module
from backend.jobs.definitions import JobDefinition
from backend.jobs.runner import JobOutcome
from backend.jobs.worker import CHAIN_MAX_DEPTH, JobWorker
from backend.repositories.admin_job_repository import ClaimedJob


class FakeSession:
    def __init__(self) -> None:
        self.commits = 0

    def commit(self):
        self.commits += 1


class FakeJobRepository:
    def __init__(self, *, enqueue_result: int | None = 77) -> None:
        self.enqueued: list[dict] = []
        self.enqueue_result = enqueue_result
        self.finished: list[dict] = []

    def enqueue(self, *, job_key, runner, requested_by, params=None, triggered_by=None, chain_depth=0):
        self.enqueued.append(
            {
                "job_key": job_key,
                "runner": runner,
                "params": params,
                "triggered_by": triggered_by,
                "chain_depth": chain_depth,
            }
        )
        return self.enqueue_result

    def mark_finished(self, job_id, *, status, exit_code, message, log_tail):
        self.finished.append({"job_id": job_id, "status": status})

    def set_log_tail(self, job_id, text):
        pass

    def cancel_requested(self, job_id):
        return False

    def mark_alert(self, job_id, *, sent_at, error=None):
        pass


class FakeDefinitionRepository:
    def __init__(self, edges: dict[str, list[tuple[str, str]]] | None = None) -> None:
        self.edges = edges or {}

    def next_of(self, job_key):
        return [
            SimpleNamespace(from_key=job_key, to_key=target, condition=condition)
            for target, condition in self.edges.get(job_key, [])
        ]


class FakeNotificationRepository:
    def enabled_emails(self, job_key):
        return []


def definition(
    key: str,
    *,
    runner: str = "server",
    params: dict | None = None,
    params_error: str | None = None,
    enabled: bool = True,
) -> JobDefinition:
    return JobDefinition(
        key=key,
        label=key,
        description="",
        argv=("-m", "scripts.demo_job"),
        script="scripts.demo_job",
        runner=runner,
        estimated_seconds=10,
        timeout_seconds=120,
        cancellable=True,
        danger=False,
        default_every_minutes=60,
        enabled=enabled,
        params=params or {"mode": "sleep"},
        params_error=params_error,
    )


def build(session, repository, definitions, *, runner="server") -> JobWorker:
    return JobWorker(
        session,
        runner=runner,
        worker_id="test:1",
        settings=Settings(_env_file=None),
        repository=repository,
        definitions=definitions,
        notifications=FakeNotificationRepository(),
    )


def run_job(monkeypatch, worker, job, catalog, outcome):
    class FakeRunner:
        def __init__(self, definition, **kwargs):
            self.definition = definition

        def run(self):
            return outcome

    monkeypatch.setattr(worker_module, "JobRunner", FakeRunner)
    return worker._execute(job, catalog)


def test_success_enqueues_the_next_job_with_its_own_params(monkeypatch):
    session, repository = FakeSession(), FakeJobRepository()
    definitions = FakeDefinitionRepository({"a": [("b", "success")]})
    worker = build(session, repository, definitions)
    catalog = {"a": definition("a"), "b": definition("b", params={"mode": "long"})}

    run_job(
        monkeypatch,
        worker,
        ClaimedJob(job_id=11, job_key="a", runner="server"),
        catalog,
        JobOutcome("succeeded", 0, None, ""),
    )

    assert repository.enqueued == [
        {
            "job_key": "b",
            "runner": "server",
            "params": {"mode": "long"},
            "triggered_by": 11,
            "chain_depth": 1,
        }
    ]


@pytest.mark.parametrize(
    "condition,status,expected",
    [
        ("success", "succeeded", True),
        ("success", "failed", False),
        ("failure", "failed", True),
        ("failure", "succeeded", False),
        ("always", "failed", True),
        ("always", "succeeded", True),
        ("success", "cancelled", False),
        ("always", "cancelled", False),
    ],
)
def test_condition_decides_whether_the_chain_continues(monkeypatch, condition, status, expected):
    session, repository = FakeSession(), FakeJobRepository()
    worker = build(session, repository, FakeDefinitionRepository({"a": [("b", condition)]}))
    catalog = {"a": definition("a"), "b": definition("b")}

    run_job(
        monkeypatch,
        worker,
        ClaimedJob(job_id=1, job_key="a", runner="server"),
        catalog,
        JobOutcome(status, 1 if status == "failed" else 0, None, ""),
    )

    assert bool(repository.enqueued) is expected


def test_one_to_many_fans_out(monkeypatch):
    session, repository = FakeSession(), FakeJobRepository()
    worker = build(session, repository, FakeDefinitionRepository({"a": [("b", "success"), ("c", "success")]}))
    catalog = {"a": definition("a"), "b": definition("b"), "c": definition("c")}

    run_job(
        monkeypatch,
        worker,
        ClaimedJob(job_id=1, job_key="a", runner="server"),
        catalog,
        JobOutcome("succeeded", 0, None, ""),
    )

    assert [item["job_key"] for item in repository.enqueued] == ["b", "c"]


def test_cross_runner_target_is_enqueued_with_its_own_runner(monkeypatch):
    session, repository = FakeSession(), FakeJobRepository()
    worker = build(session, repository, FakeDefinitionRepository({"a": [("b", "success")]}))
    catalog = {"a": definition("a"), "b": definition("b", runner="windows")}

    run_job(
        monkeypatch,
        worker,
        ClaimedJob(job_id=1, job_key="a", runner="server"),
        catalog,
        JobOutcome("succeeded", 0, None, ""),
    )

    assert repository.enqueued[0]["runner"] == "windows"


def test_already_active_target_is_skipped_without_failing(monkeypatch):
    session, repository = FakeSession(), FakeJobRepository(enqueue_result=None)
    worker = build(session, repository, FakeDefinitionRepository({"a": [("b", "success")]}))
    catalog = {"a": definition("a"), "b": definition("b")}

    outcome = run_job(
        monkeypatch,
        worker,
        ClaimedJob(job_id=1, job_key="a", runner="server"),
        catalog,
        JobOutcome("succeeded", 0, None, ""),
    )

    assert outcome.status == "succeeded"
    assert len(repository.enqueued) == 1  # 有試著排，但資料庫回 None


def test_disabled_or_broken_target_is_skipped(monkeypatch):
    session, repository = FakeSession(), FakeJobRepository()
    worker = build(session, repository, FakeDefinitionRepository({"a": [("b", "success"), ("c", "success")]}))
    catalog = {
        "a": definition("a"),
        "b": definition("b", enabled=False),
        "c": definition("c", params_error="參數不符"),
    }

    run_job(
        monkeypatch,
        worker,
        ClaimedJob(job_id=1, job_key="a", runner="server"),
        catalog,
        JobOutcome("succeeded", 0, None, ""),
    )

    assert repository.enqueued == []


def test_chain_depth_is_capped(monkeypatch):
    session, repository = FakeSession(), FakeJobRepository()
    worker = build(session, repository, FakeDefinitionRepository({"a": [("b", "success")]}))
    catalog = {"a": definition("a"), "b": definition("b")}

    run_job(
        monkeypatch,
        worker,
        ClaimedJob(job_id=1, job_key="a", runner="server", chain_depth=CHAIN_MAX_DEPTH),
        catalog,
        JobOutcome("succeeded", 0, None, ""),
    )

    assert repository.enqueued == []


def test_job_snapshot_wins_over_changed_definition(monkeypatch):
    """排入後才改定義，執行時仍用當時的快照。"""
    session, repository = FakeSession(), FakeJobRepository()
    worker = build(session, repository, FakeDefinitionRepository())
    seen = {}

    class FakeRunner:
        def __init__(self, definition, **kwargs):
            seen["params"] = definition.params

        def run(self):
            return JobOutcome("succeeded", 0, None, "")

    monkeypatch.setattr(worker_module, "JobRunner", FakeRunner)
    catalog = {"a": definition("a", params={"mode": "sleep"})}

    worker._execute(
        ClaimedJob(job_id=1, job_key="a", runner="server", params={"mode": "long"}),
        catalog,
    )

    assert seen["params"] == {"mode": "long"}


def test_definition_with_param_mismatch_fails_before_running(monkeypatch):
    session, repository = FakeSession(), FakeJobRepository()
    worker = build(session, repository, FakeDefinitionRepository())

    class ExplodingRunner:  # pragma: no cover - 不該被建立
        def __init__(self, *args, **kwargs):
            raise AssertionError("不該啟動")

    monkeypatch.setattr(worker_module, "JobRunner", ExplodingRunner)
    catalog = {"a": definition("a", params_error="不認得的參數：x")}

    outcome = worker._execute(
        ClaimedJob(job_id=1, job_key="a", runner="server"), catalog
    )

    assert outcome.status == "failed"
    assert "參數與程式表頭不一致" in outcome.message
    assert repository.finished[0]["status"] == "failed"
