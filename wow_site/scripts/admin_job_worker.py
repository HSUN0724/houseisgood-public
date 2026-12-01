"""批次任務的 worker：常駐行程，預設每 5 秒 tick 一次。

用法（在伺服器的 tmux 裡開一個視窗）：

    ADMIN_JOB_WORKER_ENABLED=true uv run python -m scripts.admin_job_worker
    uv run python -m scripts.admin_job_worker --once      # 跑一輪就結束（驗證用）

**不會**被 cron 呼叫，也不需要 cron：到期的排程存在 `wow.admin_job_schedule`，
由 worker 自己換算成待辦。停掉 worker 就等於停掉所有排程，這是刻意的。

必須明確設定 `ADMIN_JOB_WORKER_ENABLED=true` 才會啟動：本機的 `.env` 若指向
正式資料庫，一不注意就會把正式環境的任務拉到自己電腦上跑。
"""

from __future__ import annotations

import argparse
import signal
import sys
import time

from backend.config.settings import settings
from backend.jobs.worker import JobWorker
from backend.persistence.db.session import SessionLocal


def _install_stop_handlers() -> None:
    """SIGTERM 也走 KeyboardInterrupt 的路徑，執行中的任務才會被收乾淨。"""

    def stop(_signum: int, _frame: object) -> None:
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)


def _report(worker: JobWorker, result) -> None:
    parts = [f"worker={worker.worker_id}", f"runner={worker.runner}"]
    if result.enqueued:
        parts.append("排程觸發：" + "、".join(result.enqueued))
    if result.orphaned:
        parts.append(f"收回孤兒任務 {result.orphaned} 筆")
    if result.purged:
        parts.append(f"清除舊紀錄 {result.purged} 筆")
    if result.job_id is not None and result.outcome is not None:
        parts.append(
            f"任務 #{result.job_id} {result.outcome.status}"
            + (f"（{result.outcome.message}）" if result.outcome.message else "")
        )
    else:
        parts.append("沒有待辦任務")
    print("[admin-job] " + "｜".join(parts), flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="管理後台的批次任務 worker")
    parser.add_argument(
        "--once",
        action="store_true",
        help="只跑一輪（領一筆任務並執行完）後結束",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=settings.admin_job_tick_seconds,
        help="兩次 tick 之間間隔幾秒",
    )
    parser.add_argument(
        "--runner",
        default="server",
        choices=("server", "windows"),
        help="要領哪一種 runner 的任務（Windows 的 GPU 任務用 windows）",
    )
    args = parser.parse_args(argv)

    if not settings.admin_job_worker_enabled:
        print(
            "[admin-job] 未啟用：請在 .env 設定 ADMIN_JOB_WORKER_ENABLED=true",
            file=sys.stderr,
            flush=True,
        )
        return 2

    _install_stop_handlers()

    with SessionLocal() as session:
        worker = JobWorker(session, runner=args.runner)

        if args.once:
            _report(worker, worker.tick())
            return 0

        print(
            f"[admin-job] 啟動 worker={worker.worker_id} runner={worker.runner} "
            f"interval={args.interval}s",
            flush=True,
        )
        while True:
            try:
                _report(worker, worker.tick())
            except KeyboardInterrupt:
                print("[admin-job] 收到停止訊號，結束", flush=True)
                return 0
            except Exception as error:  # noqa: BLE001 - 常駐行程不能被單次錯誤帶走
                # 資料庫暫時連不上時，等下一輪再試；不要把 worker 打死。
                print(f"[admin-job] tick 失敗：{error!r}", file=sys.stderr, flush=True)

            try:
                time.sleep(args.interval)
            except KeyboardInterrupt:
                print("[admin-job] 收到停止訊號，結束", flush=True)
                return 0


if __name__ == "__main__":
    raise SystemExit(main())
