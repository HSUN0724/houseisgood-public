"""批次任務的資料存取：`wow.admin_job`、`wow.admin_job_schedule`、
`wow.admin_worker`。

交易由呼叫端（service 或 worker）負責；這裡只做 SQL。

時間一律用資料庫的 `now()`：排程推進、任務開始與結束都交給 DB，
避免 worker 與 API 的時鐘不同步時算出奇怪的間隔。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from backend.jobs.schedule import next_run_at
from backend.models.admin_job import AdminJob, AdminJobSchedule, AdminWorker


@dataclass(frozen=True)
class ClaimedJob:
    """worker 領到的任務；只帶執行需要的欄位。"""

    job_id: int
    job_key: int
    runner: str
    #: 排入時快照的參數值。
    params: dict = field(default_factory=dict)
    #: 接續鏈的深度（0 = 手動或排程觸發）。
    chain_depth: int = 0


class AdminJobRepository:
    """任務、排程與 worker 心跳。"""

    def __init__(self, session: Session) -> None:
        self.session = session

    # ---- 任務 ----

    def enqueue(
        self,
        *,
        job_key: int,
        runner: str,
        requested_by: int | None,
        params: dict | None = None,
        triggered_by: int | None = None,
        chain_depth: int = 0,
    ) -> int | None:
        """建立一筆待辦；同一個任務已在排隊或執行中時回 `None`。

        `status IN ('pending', 'running')` 上有 partial unique index，
        因此這裡用 `ON CONFLICT DO NOTHING`——排程撞上手動觸發時直接跳過，
        不需要先查再寫（也就沒有競態）。
        """

        stmt = (
            pg_insert(AdminJob)
            .values(
                job_key=job_key,
                runner=runner,
                requested_by=requested_by,
                status="pending",
                params=params or {},
                triggered_by_job_id=triggered_by,
                chain_depth=chain_depth,
            )
            .on_conflict_do_nothing()
            .returning(AdminJob.job_id)
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def claim_pending(self, *, runner: str, worker_id: str) -> ClaimedJob | None:
        """領取一筆待辦並標成執行中。

        `FOR UPDATE SKIP LOCKED` 讓兩個 worker 同時領取時不會互等，
        也不會領到同一筆。
        """

        job_id = self.session.scalar(
            select(AdminJob.job_id)
            .where(AdminJob.status == "pending", AdminJob.runner == runner)
            .order_by(AdminJob.job_id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if job_id is None:
            return None

        row = self.session.execute(
            update(AdminJob)
            .where(AdminJob.job_id == job_id)
            .values(status="running", started_at=func.now(), worker_id=worker_id)
            .returning(
                AdminJob.job_id,
                AdminJob.job_key,
                AdminJob.runner,
                AdminJob.params,
                AdminJob.chain_depth,
            )
        ).one()
        return ClaimedJob(
            job_id=row.job_id,
            job_key=row.job_key,
            runner=row.runner,
            params=row.params or {},
            chain_depth=row.chain_depth,
        )

    def has_active_job(self, job_key: int) -> bool:
        """該任務是否正在排隊或執行中（有的話不能刪定義）。"""

        count = self.session.scalar(
            select(func.count())
            .select_from(AdminJob)
            .where(
                AdminJob.job_key == job_key,
                AdminJob.status.in_(("pending", "running")),
            )
        )
        return bool(count)

    def get(self, job_id: int) -> AdminJob | None:
        return self.session.get(AdminJob, job_id)

    def list_recent(self, limit: int = 20) -> list[AdminJob]:
        stmt = (
            select(AdminJob)
            .order_by(AdminJob.requested_at.desc(), AdminJob.job_id.desc())
            .limit(limit)
        )
        return list(self.session.scalars(stmt))

    def set_log_tail(self, job_id: int, log_tail: str) -> None:
        """執行中持續更新輸出尾端，畫面才看得到進度。"""

        self.session.execute(
            update(AdminJob)
            .where(AdminJob.job_id == job_id)
            .values(log_tail=log_tail)
        )

    def mark_finished(
        self,
        job_id: int,
        *,
        status: str,
        exit_code: int | None,
        message: str | None,
        log_tail: str | None,
    ) -> None:
        self.session.execute(
            update(AdminJob)
            .where(AdminJob.job_id == job_id)
            .values(
                status=status,
                exit_code=exit_code,
                message=message,
                log_tail=log_tail,
                finished_at=func.now(),
            )
        )

    def mark_alert(
        self,
        job_id: int,
        *,
        sent_at: datetime | None,
        error: str | None = None,
    ) -> None:
        """記下失敗通知的寄送結果（成功記時間、失敗記原因）。"""

        values: dict = {}
        if sent_at is not None:
            values["alert_sent_at"] = sent_at
        if error is not None:
            values["alert_error"] = error
        if not values:
            return
        self.session.execute(
            update(AdminJob).where(AdminJob.job_id == job_id).values(**values)
        )

    def cancel(self, job_id: int) -> str:
        """取消任務。

        回傳 `cancelled`（原本在排隊）、`requested`（執行中，已標記）、
        `closed`（已結束或不存在）。執行中的任務由 worker 在下一輪看到
        標記後送出 SIGTERM。
        """

        result = self.session.execute(
            update(AdminJob)
            .where(AdminJob.job_id == job_id, AdminJob.status == "pending")
            .values(
                status="cancelled",
                message="已取消",
                finished_at=func.now(),
            )
        )
        if result.rowcount:
            return "cancelled"

        result = self.session.execute(
            update(AdminJob)
            .where(
                AdminJob.job_id == job_id,
                AdminJob.status == "running",
                AdminJob.cancel_requested_at.is_(None),
            )
            .values(cancel_requested_at=func.now())
        )
        return "requested" if result.rowcount else "closed"

    def cancel_requested(self, job_id: int) -> bool:
        """worker 輪詢用：這位管理員是不是按了取消。"""

        value = self.session.scalar(
            select(AdminJob.cancel_requested_at).where(AdminJob.job_id == job_id)
        )
        return value is not None

    def fail_orphaned(self, *, offline_seconds: int) -> int:
        """把「執行中但 worker 已失聯」的任務標成失敗。

        worker 被 Ctrl-C、機器重開或行程當掉時，任務會永遠停在 running；
        沒有這一步，畫面上就永遠是「執行中」。
        """

        alive = select(AdminWorker.worker_id).where(
            AdminWorker.last_seen_at
            >= func.now() - func.make_interval(0, 0, 0, 0, 0, 0, offline_seconds)
        )
        result = self.session.execute(
            update(AdminJob)
            .where(
                AdminJob.status == "running",
                or_(AdminJob.worker_id.is_(None), AdminJob.worker_id.not_in(alive)),
            )
            .values(
                status="failed",
                message="worker 已離線，任務中斷",
                finished_at=func.now(),
            )
        )
        return result.rowcount

    def purge_finished(self, *, retention_days: int) -> int:
        """清掉太舊的已結束紀錄（demo 任務每分鐘跑一次會累積很快）。"""

        result = self.session.execute(
            delete(AdminJob).where(
                AdminJob.status.not_in(("pending", "running")),
                AdminJob.requested_at
                < func.now() - func.make_interval(0, 0, 0, retention_days),
            )
        )
        return result.rowcount

    # ---- 排程 ----

    def list_schedules(self) -> list[AdminJobSchedule]:
        return list(self.session.scalars(select(AdminJobSchedule)))

    def get_schedule(self, job_key: int) -> AdminJobSchedule | None:
        return self.session.get(AdminJobSchedule, job_key)

    def upsert_schedule(
        self,
        *,
        job_key: int,
        enabled: bool,
        kind: str,
        every_minutes: int | None,
        recurrence: dict | None,
        next_run_at: datetime | None,
        updated_by: int | None,
    ) -> None:
        values = {
            "kind": kind,
            "every_minutes": every_minutes,
            "recurrence": recurrence,
            "next_run_at": next_run_at,
        }
        stmt = (
            pg_insert(AdminJobSchedule)
            .values(
                job_key=job_key,
                enabled=enabled,
                updated_by=updated_by,
                updated_at=func.now(),
                **values,
            )
            .on_conflict_do_update(
                index_elements=[AdminJobSchedule.job_key],
                set_={
                    "enabled": enabled,
                    "updated_by": updated_by,
                    "updated_at": func.now(),
                    **values,
                },
            )
        )
        self.session.execute(stmt)

    def due_schedules(self) -> list[str]:
        """到期的排程 key；同一筆不會被兩個 worker 同時撿到。"""

        stmt = (
            select(AdminJobSchedule.job_key)
            .where(
                AdminJobSchedule.enabled.is_(True),
                AdminJobSchedule.next_run_at <= func.now(),
            )
            .order_by(AdminJobSchedule.next_run_at)
            .with_for_update(skip_locked=True)
        )
        return list(self.session.scalars(stmt))

    def delete_schedule(self, job_key: int) -> bool:
        """刪除某個任務的排程；任務被刪掉時一起清，免得留下孤兒。"""

        result = self.session.execute(
            delete(AdminJobSchedule).where(AdminJobSchedule.job_key == job_key)
        )
        return bool(result.rowcount)

    def advance_schedule(self, job_key: int, *, now: datetime) -> None:
        """推進排程：算出嚴格晚於 `now` 的下一次時間。

        * `interval`：`now + every_minutes`。刻意不用 `next_run_at + interval`：
          worker 停了三個小時再開，不會一次補跑一大串。
        * `calendar`：下一個符合「月／日／時／分」的時間。

        算不出下一次（例如規則被改壞）時把排程停用，避免每一輪 tick 都撞
        上 `enabled = false OR next_run_at IS NOT NULL` 的約束。
        """

        schedule = self.session.get(AdminJobSchedule, job_key)
        if schedule is None:
            return

        following = next_run_at(
            kind=schedule.kind,
            every_minutes=schedule.every_minutes,
            recurrence=schedule.recurrence,
            after=now,
        )
        self.session.execute(
            update(AdminJobSchedule)
            .where(AdminJobSchedule.job_key == job_key)
            .values(
                next_run_at=following,
                last_enqueued_at=func.now(),
                enabled=following is not None,
            )
        )

    # ---- worker 心跳 ----

    def heartbeat(
        self,
        *,
        worker_id: str,
        runner: str,
        hostname: str,
        pid: int | None,
    ) -> None:
        stmt = (
            pg_insert(AdminWorker)
            .values(worker_id=worker_id, runner=runner, hostname=hostname, pid=pid)
            .on_conflict_do_update(
                index_elements=[AdminWorker.worker_id],
                set_={
                    "runner": runner,
                    "hostname": hostname,
                    "pid": pid,
                    "last_seen_at": func.now(),
                },
            )
        )
        self.session.execute(stmt)

    def list_workers(self) -> list[AdminWorker]:
        return list(self.session.scalars(select(AdminWorker)))
