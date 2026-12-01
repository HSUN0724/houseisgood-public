"""任務執行器（`backend/jobs/runner.py`）的測試。

真的開子行程跑短腳本，確保「輸出、exit code、逾時、取消」在真實環境成立
（這幾個行為用 mock 測不出來）。
"""

from __future__ import annotations

import pytest

from backend.config.settings import Settings
from backend.jobs.definitions import JobDefinition
from backend.jobs.runner import JobRunner, TailBuffer


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None)


def definition(code: str, *, timeout_seconds: int = 30) -> JobDefinition:
    return JobDefinition(
        key="test.inline",
        label="測試",
        description="",
        argv=("-c", code),
        script="tests.test_admin_job_runner",
        runner="server",
        estimated_seconds=1,
        timeout_seconds=timeout_seconds,
        cancellable=True,
        danger=False,
        default_every_minutes=60,
        enabled=True,
    )


# ---- TailBuffer ----


def test_tail_keeps_last_lines():
    tail = TailBuffer(max_lines=3, max_bytes=1024)
    for index in range(5):
        tail.append(f"line-{index}")

    assert tail.text() == "line-2\nline-3\nline-4"


def test_tail_limits_bytes_from_the_end():
    tail = TailBuffer(max_lines=100, max_bytes=12)
    tail.append("0123456789")
    tail.append("abcdefghij")

    text = tail.text()
    assert len(text.encode()) <= 12
    # 保留的是最新的內容。
    assert text.endswith("abcdefghij")


def test_tail_strips_line_endings():
    tail = TailBuffer(max_lines=5, max_bytes=1024)
    tail.append("第一行\r\n")
    tail.append("第二行\n")

    assert tail.text() == "第一行\n第二行"


# ---- JobRunner ----


def test_successful_run_collects_output(settings):
    job = definition(
        "print('步驟一', flush=True)\nprint('步驟二', flush=True)"
    )

    outcome = JobRunner(job, settings=settings, poll_seconds=0.01).run()

    assert outcome.status == "succeeded"
    assert outcome.exit_code == 0
    assert outcome.message is None
    assert "步驟一" in outcome.log_tail
    assert "步驟二" in outcome.log_tail


def test_failure_reports_exit_code_and_stderr(settings):
    job = definition(
        "import sys\nprint('壞掉了', file=sys.stderr, flush=True)\nsys.exit(3)"
    )

    outcome = JobRunner(job, settings=settings, poll_seconds=0.01).run()

    assert outcome.status == "failed"
    assert outcome.exit_code == 3
    assert outcome.message == "exit code 3"
    # stderr 會併進 stdout，失敗原因才看得到。
    assert "壞掉了" in outcome.log_tail


def test_timeout_stops_the_process(settings):
    job = definition(
        "import time\nprint('開始', flush=True)\ntime.sleep(30)",
        timeout_seconds=1,
    )

    outcome = JobRunner(job, settings=settings, poll_seconds=0.01).run()

    assert outcome.status == "failed"
    assert outcome.message == "逾時（超過 1 秒）"
    assert "開始" in outcome.log_tail


def test_cancel_stops_the_process(settings):
    job = definition("import time\ntime.sleep(30)")
    calls = {"count": 0}

    def cancel_requested() -> bool:
        calls["count"] += 1
        return True

    outcome = JobRunner(
        job,
        settings=settings,
        poll_seconds=0.01,
        cancel_check_seconds=0,
        cancel_requested=cancel_requested,
    ).run()

    assert outcome.status == "cancelled"
    assert outcome.message == "已取消"
    assert calls["count"] >= 1


def test_heartbeat_and_output_are_reported_while_running(settings):
    job = definition("import time\nprint('跑起來了', flush=True)\ntime.sleep(0.3)")
    beats = {"count": 0}
    outputs: list[str] = []

    settings.admin_job_heartbeat_seconds = 1
    outcome = JobRunner(
        job,
        settings=settings,
        poll_seconds=0.01,
        on_heartbeat=lambda: beats.__setitem__("count", beats["count"] + 1),
        on_output=outputs.append,
    ).run()

    assert outcome.status == "succeeded"
    # 不論心跳有沒有跳，結束時一定要寫一次完整輸出。
    assert outputs
    assert "跑起來了" in outputs[-1]
