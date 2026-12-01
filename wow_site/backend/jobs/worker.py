"""worker 的一次 tick：心跳 → 收屍 → 排程 → 領任務並執行。

放在這裡而不是 script 裡，是為了能用假的 Session／Repository 測
（`tests/test_admin_job_worker.py`）。真正的常駐迴圈在
`scripts/admin_job_worker.py`。
"""

from __future__ import annotations

import os
import socket
import time
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone

import structlog

from sqlalchemy.orm import Session

from backend.config.settings import Settings, settings as default_settings
from backend.jobs.alerts import AlertSender, AlertThrottle, build_failure_alert
from backend.jobs.definitions import JobDefinition, load_definitions
from backend.jobs.runner import JobOutcome, JobRunner
from backend.persistence.mail.smtp import SmtpMailSender
from backend.repositories.admin_job_definition_repository import (
    AdminJobDefinitionRepository,
)
from backend.repositories.admin_job_notification_repository import (
    AdminJobNotificationRepository,
)
from backend.repositories.admin_job_repository import AdminJobRepository, ClaimedJob

logger = structlog.get_logger("admin_job")

#: 接續鏈最多幾層；避免設定錯誤時無限延伸（循環在服務層已擋掉）。
CHAIN_MAX_DEPTH = 20

#: 哪種結果會觸發哪種條件的邊。
_CONDITION_MATCH = {
    "success": ("succeeded",),
    "failure": ("failed",),
    "always": ("succeeded", "failed"),
}


@dataclass
class TickResult:
    """一次 tick 做了什麼；`--once` 與測試都看這個。"""

    enqueued: list[str] = field(default_factory=list)
    orphaned: int = 0
    purged: int = 0
    job_id: int | None = None
    outcome: JobOutcome | None = None


class JobWorker:
    """一個 runner 的 worker。"""

    def __init__(
        self,
        session: Session,
        *,
        runner: str = "server",
        worker_id: str | None = None,
        settings: Settings | None = None,
        repository: AdminJobRepository | None = None,
        definitions: AdminJobDefinitionRepository | None = None,
        notifications: AdminJobNotificationRepository | None = None,
        mail: AlertSender | None = None,
        throttle: AlertThrottle | None = None,
    ) -> None:
        self.session = session
        self.settings = settings or default_settings
        self.runner = runner
        self.worker_id = worker_id or f"{socket.gethostname()}:{os.getpid()}"
        self.jobs = repository or AdminJobRepository(session)
        self.definitions = definitions or AdminJobDefinitionRepository(session)
        self.notifications = notifications or AdminJobNotificationRepository(session)
        self.mail: AlertSender = mail or SmtpMailSender(self.settings)
        self.throttle = throttle or AlertThrottle(
            self.settings.admin_job_alert_cooldown_minutes
        )

        # 排程與領任務每 tick 都做（要即時）；心跳／收屍／清舊紀錄降頻，
        # 避免每 5 秒都對資料庫寫入。
        self._clock = time.monotonic
        self._last_heartbeat: float | None = None
        self._last_reap: float | None = None
        self._last_purge: float | None = None

    def tick(self, now: datetime | None = None) -> TickResult:
        """跑一輪。有任務就執行完才回來（呼叫端要預期它會很久）。"""

        result = TickResult()
        current = now or datetime.now(timezone.utc)

        current_monotonic = self._clock()
        if self._due(self._last_heartbeat, self.settings.admin_job_worker_heartbeat_seconds):
            self._heartbeat()
            self._last_heartbeat = current_monotonic

        if self._due(self._last_reap, self.settings.admin_job_reap_seconds):
            result.orphaned = self.jobs.fail_orphaned(
                offline_seconds=self.settings.admin_job_offline_seconds
            )
            self._last_reap = current_monotonic

        if self._due(self._last_purge, self.settings.admin_job_purge_seconds):
            result.purged = self.jobs.purge_finished(
                retention_days=self.settings.admin_job_retention_days
            )
            self._last_purge = current_monotonic
        # 目錄每輪重新讀：後台新增或停用任務不必重啟 worker。
        catalog = load_definitions(self.definitions)
        result.enqueued = self._enqueue_due(current, catalog)
        self.session.commit()

        claimed = self.jobs.claim_pending(
            runner=self.runner, worker_id=self.worker_id
        )
        # 領到就立刻 commit 放掉資料列鎖：真正的執行可能要好幾分鐘，
        # 不能讓交易一直開著（會變成 idle in transaction）。
        self.session.commit()
        if claimed is None:
            return result

        result.job_id = claimed.job_id
        result.outcome = self._execute(claimed, catalog)
        return result

    # ---- 步驟 ----

    def _due(self, last: float | None, interval_seconds: float) -> bool:
        """到時間了嗎？第一次（`last is None`）一律視為到期。"""

        if interval_seconds <= 0:
            return True
        if last is None:
            return True
        return self._clock() - last >= interval_seconds

    def _heartbeat(self) -> None:
        self.jobs.heartbeat(
            worker_id=self.worker_id,
            runner=self.runner,
            hostname=socket.gethostname(),
            pid=os.getpid(),
        )

    def _enqueue_due(
        self, now: datetime, catalog: dict[int, JobDefinition]
    ) -> list[str]:
        """把到期的排程變成待辦；只處理屬於自己 runner 的任務。"""

        enqueued: list[str] = []
        for key in self.jobs.due_schedules():
            definition = catalog.get(key)
            # 先推進排程再判斷，任務從目錄移除後才不會每個 tick 都被撿到。
            self.jobs.advance_schedule(key, now=now)
            if (
                definition is None
                or not definition.enabled
                or definition.runner != self.runner
            ):
                continue
            job_id = self.jobs.enqueue(
                job_key=key,
                runner=definition.runner,
                requested_by=None,
                params=definition.params,
            )
            if job_id is not None:
                # 一律轉字串：正式環境的 job_key 是資料表主鍵（int），但
                # `scripts/admin_job_worker._report` 直接 join 這份清單。
                enqueued.append(str(key))
        return enqueued

    def _execute(self, job: ClaimedJob, catalog: dict[int, JobDefinition]) -> JobOutcome:
        definition = catalog.get(job.job_key)
        if definition is None:
            outcome = JobOutcome(
                "failed", None, f"任務已從目錄移除：{job.job_key}", ""
            )
            self._finish(job.job_id, outcome)
            return outcome

        if definition.params_error:
            outcome = JobOutcome(
                "failed",
                None,
                f"參數與程式表頭不一致：{definition.params_error}",
                "",
            )
            self._finish(job.job_id, outcome)
            self._notify_failure(
                job.job_id, definition, outcome,
                datetime.now(timezone.utc), datetime.now(timezone.utc),
            )
            return outcome

        # 用排入時的快照，之後改定義不影響已經排隊的這一筆。
        definition = replace(definition, params=job.params or definition.params)
        runner = JobRunner(
            definition,
            settings=self.settings,
            on_heartbeat=self._heartbeat_commit,
            on_output=lambda text: self._save_log(job.job_id, text),
            cancel_requested=lambda: self._cancel_requested(job.job_id),
        )
        started_at = datetime.now(timezone.utc)
        outcome = runner.run()
        finished_at = datetime.now(timezone.utc)
        self._finish(job.job_id, outcome)
        self._notify_failure(
            job.job_id, definition, outcome, started_at, finished_at
        )
        self._trigger_next(job, definition, outcome, catalog)
        return outcome

    def _trigger_next(
        self,
        job: ClaimedJob,
        definition: JobDefinition,
        outcome: JobOutcome,
        catalog: dict[int, JobDefinition],
    ) -> None:
        """完成後把符合條件的後續任務排進佇列；失敗只記 log。"""

        if outcome.status == "cancelled":
            return
        edges = self.definitions.next_of(definition.key)
        if not edges:
            return
        if job.chain_depth >= CHAIN_MAX_DEPTH:
            logger.warning(
                "admin_job.chain.too_deep",
                job_key=definition.key,
                depth=job.chain_depth,
            )
            return

        for edge in edges:
            if outcome.status not in _CONDITION_MATCH.get(edge.condition, ()):
                continue
            target = catalog.get(edge.to_key)
            if target is None or not target.enabled or target.params_error:
                logger.info(
                    "admin_job.chain.skipped",
                    from_key=definition.key,
                    to_key=edge.to_key,
                    reason="target_unavailable",
                )
                continue
            job_id = self.jobs.enqueue(
                job_key=target.key,
                runner=target.runner,
                requested_by=None,
                params=target.params,
                triggered_by=job.job_id,
                chain_depth=job.chain_depth + 1,
            )
            self.session.commit()
            if job_id is None:
                logger.info(
                    "admin_job.chain.skipped",
                    from_key=definition.key,
                    to_key=edge.to_key,
                    reason="already_active",
                )
            else:
                logger.info(
                    "admin_job.chain.enqueued",
                    from_key=definition.key,
                    to_key=edge.to_key,
                    job_id=job_id,
                )

    def _finish(self, job_id: int, outcome: JobOutcome) -> None:
        self.jobs.mark_finished(
            job_id,
            status=outcome.status,
            exit_code=outcome.exit_code,
            message=outcome.message,
            log_tail=outcome.log_tail,
        )
        self.session.commit()

    # ---- 失敗通知 ----

    def _notify_failure(
        self,
        job_id: int,
        definition: JobDefinition,
        outcome: JobOutcome,
        started_at: datetime,
        finished_at: datetime,
    ) -> None:
        """任務失敗時寄信給這個任務的收件人。

        通知失敗（沒收件人、冷卻中、SMTP 掛掉）都只記 log，不能影響任務結果。
        """

        if outcome.status != "failed":
            return

        recipients = self.notifications.enabled_emails(definition.key)
        if not recipients:
            return

        now = datetime.now(timezone.utc)
        # 任務可以覆寫冷卻時間（None = 跟隨全域設定）。
        if not self.throttle.should_send(
            definition.key, now, definition.alert_cooldown_minutes
        ):
            logger.info(
                "admin_job.alert.skipped", job_key=definition.key, reason="cooldown"
            )
            return

        subject, body = build_failure_alert(
            definition=definition,
            outcome=outcome,
            started_at=started_at,
            finished_at=finished_at,
            base_url=self.settings.admin_base_url,
        )

        sent = False
        errors: list[str] = []
        for email in recipients:
            try:
                self.mail.send(email=email, subject=subject, body=body)
                sent = True
            except Exception as error:
                # 寄信失敗不影響任務狀態；下一次失敗會再試。
                errors.append(f"{email}: {error}")
                logger.warning(
                    "admin_job.alert.failed", job_key=definition.key, email=email,
                    exc_info=True,
                )

        if sent:
            self.throttle.mark(definition.key, now)
            self.jobs.mark_alert(job_id, sent_at=now)
            logger.info(
                "admin_job.alert.sent",
                job_key=definition.key,
                recipients=len(recipients),
            )
        else:
            # 全部失敗時記下來，後台才看得到「為什麼沒收到」。
            self.jobs.mark_alert(
                job_id, sent_at=None, error="；".join(errors)[:500]
            )
        self.session.commit()

    # ---- 回呼 ----

    def _heartbeat_commit(self) -> None:
        # 執行中的心跳由 runner 觸發；順便更新時間戳，下一輪就不用再寫一次。
        self._heartbeat()
        self._last_heartbeat = self._clock()
        self.session.commit()

    def _save_log(self, job_id: int, text: str) -> None:
        self.jobs.set_log_tail(job_id, text)
        self.session.commit()

    def _cancel_requested(self, job_id: int) -> bool:
        requested = self.jobs.cancel_requested(job_id)
        # 讀取也要結束交易，否則每個 tick 都會留下一個 idle in transaction。
        self.session.commit()
        return requested
