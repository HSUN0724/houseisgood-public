"""執行單一任務：`Popen` 加上輪詢迴圈。

用 `Popen` 而不是 `subprocess.run`，因為執行期間還要同時做四件事：

1. **心跳**：任務跑很久時 worker 不能看起來像死了（否則會被自己的收屍規則
   標成失敗）；
2. **即時輸出**：把 stdout 尾端寫回資料庫，畫面上才看得到進度；
3. **取消**：管理員按了取消就送 SIGTERM（逾期 SIGKILL）；
4. **逾時**：超過任務定義的秒數就砍掉，避免卡死一整天。

這個類別刻意不碰資料庫：心跳、輸出、取消都透過 callback 傳出去，
因此可以單獨測試（見 `tests/test_admin_job_runner.py`）。
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from backend.config.settings import PROJECT_ROOT, Settings, settings as default_settings
from backend.jobs.definitions import JobDefinition


class TailBuffer:
    """保留最後 N 行、且最多 M 位元組的輸出。

    單行可能非常長（例如一整段 traceback），所以除了行數還要限制位元組；
    超過時從**後面**切，保留最新內容。
    """

    def __init__(self, *, max_lines: int = 200, max_bytes: int = 16 * 1024) -> None:
        self._lines: deque[str] = deque(maxlen=max_lines)
        self.max_bytes = max_bytes
        self._lock = threading.Lock()

    def append(self, line: str) -> None:
        with self._lock:
            self._lines.append(line.rstrip("\r\n"))

    def text(self) -> str:
        with self._lock:
            joined = "\n".join(self._lines)

        encoded = joined.encode("utf-8")
        if len(encoded) <= self.max_bytes:
            return joined
        # 從尾端切；開頭被切掉半個字元時用 ignore 丟掉它。
        return encoded[-self.max_bytes :].decode("utf-8", errors="ignore")


@dataclass(frozen=True)
class JobOutcome:
    """任務執行的結果。"""

    status: str  # succeeded / failed / cancelled
    exit_code: int | None
    message: str | None
    log_tail: str


class JobRunner:
    """執行一個 :class:`JobDefinition`。"""

    def __init__(
        self,
        definition: JobDefinition,
        *,
        on_output: Callable[[str], None] | None = None,
        on_heartbeat: Callable[[], None] | None = None,
        cancel_requested: Callable[[], bool] | None = None,
        settings: Settings | None = None,
        poll_seconds: float = 0.5,
        cancel_check_seconds: float = 2.0,
    ) -> None:
        self.definition = definition
        self.on_output = on_output
        self.on_heartbeat = on_heartbeat
        self.cancel_requested = cancel_requested
        self.settings = settings or default_settings
        self.poll_seconds = poll_seconds
        self.cancel_check_seconds = cancel_check_seconds

    def run(self) -> JobOutcome:
        tail = TailBuffer(
            max_lines=self.settings.admin_job_log_tail_lines,
            max_bytes=self.settings.admin_job_log_tail_bytes,
        )

        env = {**os.environ, "PYTHONUNBUFFERED": "1"}
        process = subprocess.Popen(
            [sys.executable, *self.definition.command()],
            cwd=str(PROJECT_ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            env=env,
        )

        reader = threading.Thread(
            target=self._pump, args=(process, tail), daemon=True
        )
        reader.start()

        cancelled = False
        timed_out = False
        interrupted = False
        started = time.monotonic()
        last_heartbeat = started
        last_cancel_check = started

        try:
            while process.poll() is None:
                now = time.monotonic()

                if now - last_heartbeat >= self.settings.admin_job_heartbeat_seconds:
                    last_heartbeat = now
                    self._heartbeat(tail)

                if (
                    self.cancel_requested is not None
                    and now - last_cancel_check >= self.cancel_check_seconds
                ):
                    last_cancel_check = now
                    if self.cancel_requested():
                        cancelled = True
                        self._stop(process)
                        break

                if now - started >= self.definition.timeout_seconds:
                    timed_out = True
                    self._stop(process)
                    break

                time.sleep(self.poll_seconds)
        except KeyboardInterrupt:
            # tmux 裡按 Ctrl-C：子行程會一起收到 SIGINT，這裡把它收乾淨，
            # 不要留下一筆永遠停在 running 的紀錄。
            interrupted = True
            self._stop(process)

        # 讀取執行緒把剩下的輸出讀完；真的卡住也不能讓 worker 停不下來。
        reader.join(timeout=5)

        exit_code = process.returncode
        log_tail = tail.text()
        if self.on_output is not None:
            self.on_output(log_tail)

        if cancelled:
            return JobOutcome("cancelled", exit_code, "已取消", log_tail)
        if timed_out:
            return JobOutcome(
                "failed",
                exit_code,
                f"逾時（超過 {self.definition.timeout_seconds} 秒）",
                log_tail,
            )
        if interrupted:
            return JobOutcome("failed", exit_code, "worker 停止", log_tail)
        if exit_code == 0:
            return JobOutcome("succeeded", 0, None, log_tail)
        return JobOutcome("failed", exit_code, f"exit code {exit_code}", log_tail)

    # ---- 內部 ----

    def _heartbeat(self, tail: TailBuffer) -> None:
        if self.on_heartbeat is not None:
            self.on_heartbeat()
        if self.on_output is not None:
            self.on_output(tail.text())

    def _pump(self, process: subprocess.Popen, tail: TailBuffer) -> None:
        """把子行程的輸出逐行收進 tail；結束時執行緒也跟著結束。"""

        stream = process.stdout
        if stream is None:  # pragma: no cover - stdout 一定會開
            return
        for line in stream:
            tail.append(line)

    def _stop(self, process: subprocess.Popen) -> None:
        """先請它結束，等不到才硬殺。"""

        if process.poll() is not None:
            return
        try:
            process.send_signal(signal.SIGTERM)
        except ProcessLookupError:  # pragma: no cover - 剛好已結束
            return
        try:
            process.wait(timeout=self.settings.admin_job_cancel_grace_seconds)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
