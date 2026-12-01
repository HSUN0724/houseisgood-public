"""批次任務的企業邏輯：目錄、佇列、取消、排程與畫面需要的組裝。

執行本身不在這裡（Service 只寫資料庫），worker 見
`backend/jobs/worker.py`。這樣 API 就算被大量點擊，也不會在 web 行程裡
跑起一支長時間的批次。

任務目錄存在資料庫（`wow.admin_job_definition`），但「能跑哪支腳本、有哪些
參數」由 `scripts/` 底下的表頭決定（`backend/jobs/batches.py`）；後台只能填值。
"""

from __future__ import annotations

from datetime import datetime, timezone

from backend.config.settings import Settings, settings as default_settings
from backend.jobs.alerts import AlertSender, build_test_alert
from backend.jobs.definitions import JobDefinition, load_definitions
from backend.jobs.schedule import (
    KIND_CALENDAR,
    KIND_INTERVAL,
    Recurrence,
    next_run_at,
    upcoming,
)
from backend.jobs.batches import BatchParamError, command_preview, discover, resolve_spec, validate_params
from backend.models.admin import AdminAuditLog
from backend.models.admin_job import AdminJob, AdminJobSchedule, AdminWorker
from backend.persistence.db.unit_of_work import UnitOfWork
from backend.persistence.mail.base import MailDeliveryError
from backend.persistence.mail.smtp import SmtpMailSender
from backend.repositories.admin_job_definition_repository import (
    AdminJobDefinitionRepository,
)
from backend.repositories.admin_job_notification_repository import (
    AdminJobNotificationRepository,
)
from backend.repositories.admin_job_repository import AdminJobRepository
from backend.repositories.admin_repository import AdminAuditRepository
from backend.schemas.admin_jobs import (
    AdminBatchInfo,
    AdminBatchParamInfo,
    AdminBatchProblemInfo,
    AdminBatchesResponse,
    AdminJobDefinitionInfo,
    AdminJobEdgeInfo,
    AdminJobNotificationInfo,
    AdminJobDetail,
    AdminJobInfo,
    AdminJobScheduleInfo,
    AdminJobSchedulePreviewResponse,
    AdminJobsResponse,
    AdminRecurrence,
    AdminWorkerInfo,
)
from backend.services.admin_job_errors import (
    AdminJobConflictError,
    AdminJobNotFoundError,
    AdminJobValidationError,
)


_UNSET = object()


class AdminJobService:
    """後台批次任務的協調者。"""

    def __init__(
        self,
        jobs: AdminJobRepository,
        definitions: AdminJobDefinitionRepository,
        notifications: AdminJobNotificationRepository,
        audits: AdminAuditRepository,
        uow: UnitOfWork,
        settings: Settings | None = None,
        mail: AlertSender | None = None,
    ) -> None:
        self.jobs = jobs
        self.definitions = definitions
        self.notifications = notifications
        self.audits = audits
        self.uow = uow
        self.settings = settings or default_settings
        self.mail: AlertSender = mail or SmtpMailSender(self.settings)

    # ---- 讀取 ----

    def overview(self, now: datetime | None = None) -> AdminJobsResponse:
        """任務目錄、排程、最近紀錄與 worker 心跳。"""

        current = now or datetime.now(timezone.utc)
        definitions = load_definitions(self.definitions)
        schedules = {row.job_key: row for row in self.jobs.list_schedules()}
        notifications: dict[str, list[AdminJobNotificationInfo]] = {}
        for row in self.notifications.list_all():
            notifications.setdefault(row.job_key, []).append(
                AdminJobNotificationInfo(email=row.email, enabled=row.enabled)
            )
        triggers = {
            edge.to_key: edge for edge in self.definitions.list_edges()
        }
        recent = self.jobs.list_recent(20)
        workers = self.jobs.list_workers()
        labels = {key: definition.label for key, definition in definitions.items()}

        last_by_key: dict[str, AdminJob] = {}
        for job in recent:
            last_by_key.setdefault(job.job_key, job)

        return AdminJobsResponse(
            generated_at=current,
            jobs=[
                self._definition_info(
                    definition,
                    schedule=schedules.get(definition.key),
                    last_job=last_by_key.get(definition.key),
                    notifications=notifications.get(definition.key, []),
                    trigger_edge=triggers.get(definition.key),
                    now=current,
                )
                for definition in definitions.values()
            ],
            recent=[
                self._job_info(job, now=current, labels=labels) for job in recent
            ],
            workers=[self._worker_info(worker, now=current) for worker in workers],
            offline_seconds=self.settings.admin_job_offline_seconds,
            smtp_configured=bool(
                self.settings.smtp_host and self.settings.smtp_from_email
            ),
            alert_cooldown_minutes=self.settings.admin_job_alert_cooldown_minutes,
        )

    def detail(self, job_id: int, now: datetime | None = None) -> AdminJobDetail:
        job = self.jobs.get(job_id)
        if job is None:
            raise AdminJobNotFoundError("找不到這筆任務")
        labels = {
            key: definition.label
            for key, definition in load_definitions(self.definitions).items()
        }
        info = self._job_info(
            job, now=now or datetime.now(timezone.utc), labels=labels
        )
        return AdminJobDetail(**info.model_dump(), log_tail=job.log_tail)

    def list_batches(self) -> AdminBatchesResponse:
        """`scripts/` 裡所有帶表頭的批次（新增任務的表單用）。"""

        specs, problems = discover()
        return AdminBatchesResponse(
            batches=[
                AdminBatchInfo(
                    module=spec.module,
                    label=spec.label,
                    summary=spec.summary,
                    runner=spec.runner,
                    timeout_seconds=spec.timeout_seconds,
                    estimated_seconds=spec.estimated_seconds,
                    default_every_minutes=spec.default_every_minutes,
                    danger=spec.danger,
                    params=[
                        AdminBatchParamInfo(
                            name=param.name,
                            label=param.label,
                            type=param.type,
                            default=param.default,
                            required=param.required,
                            min=param.minimum,
                            max=param.maximum,
                            choices=list(param.choices),
                            help=param.help,
                        )
                        for param in spec.params
                    ],
                )
                for spec in specs
            ],
            problems=[
                AdminBatchProblemInfo(path=str(problem.path.name), message=problem.message)
                for problem in problems
            ],
        )

    # ---- 寫入 ----

    def request_run(
        self,
        key: int,
        *,
        admin_id: int | None,
        params: dict | None = None,
        ip: str | None = None,
    ) -> AdminJobInfo:
        """把任務排入佇列；真正執行的是 worker。

        `params` 只覆寫這一次的執行，不會寫回任務定義。
        """

        definition = self._definitions().get(key)
        if definition is None:
            raise AdminJobNotFoundError("找不到這個任務")
        if not definition.enabled:
            raise AdminJobConflictError("這個任務已停用")
        if definition.params_error:
            raise AdminJobConflictError(
                f"參數與程式表頭不一致，請重新儲存任務：{definition.params_error}"
            )

        values = definition.params
        if params:
            if definition.spec is None:  # pragma: no cover - params_error 已先擋
                raise AdminJobConflictError("這支腳本已不在批次目錄")
            try:
                values = validate_params(definition.spec, {**definition.params, **params})
            except BatchParamError as error:
                raise AdminJobValidationError(str(error)) from error

        # 沒有 worker 就只是排隊；直接擋掉，避免使用者以為已經開始跑。
        if not self._worker_online(definition.runner):
            raise AdminJobConflictError(
                f"目前沒有在線的 {definition.runner} worker，無法執行"
            )

        job_id = self.jobs.enqueue(
            job_key=definition.key,
            runner=definition.runner,
            requested_by=admin_id,
            params=values,
        )
        if job_id is None:
            raise AdminJobConflictError("這個任務已在排隊或執行中")

        self._audit(
            "admin.job.run",
            admin_id=admin_id,
            ip=ip,
            target_id=str(job_id),
            detail={
                "job_key": definition.key,
                "runner": definition.runner,
                "params": values,
            },
        )
        self.uow.commit()

        job = self.jobs.get(job_id)
        if job is None:  # pragma: no cover - 剛建立的資料一定查得到
            raise AdminJobNotFoundError("找不到這筆任務")
        return self._job_info(job, labels={definition.key: definition.label})

    def cancel(
        self,
        job_id: int,
        *,
        admin_id: int | None,
        ip: str | None = None,
    ) -> AdminJobInfo:
        job = self.jobs.get(job_id)
        if job is None:
            raise AdminJobNotFoundError("找不到這筆任務")

        result = self.jobs.cancel(job_id)
        if result == "closed":
            raise AdminJobConflictError("任務已結束，無法取消")

        self._audit(
            "admin.job.cancel",
            admin_id=admin_id,
            ip=ip,
            target_id=str(job_id),
            detail={"job_key": job.job_key, "result": result},
        )
        self.uow.commit()

        refreshed = self.jobs.get(job_id)
        if refreshed is None:  # pragma: no cover - 剛更新過的資料一定還在
            raise AdminJobNotFoundError("找不到這筆任務")
        return self._job_info(refreshed)

    def create_definition(
        self,
        *,
        script: str,
        label: str,
        description: str,
        estimated_seconds: int,
        timeout_seconds: int,
        default_every_minutes: int,
        admin_id: int | None,
        params: dict | None = None,
        ip: str | None = None,
        now: datetime | None = None,
    ) -> AdminJobDefinitionInfo:
        """新增任務；模組必須在 `scripts/` 內且有表頭，參數依表頭驗證。

        `job_key` 由資料庫序列配發，呼叫端不能指定。
        """

        spec = resolve_spec(script)
        if spec is None:
            raise AdminJobValidationError("找不到這個批次模組，或它沒有表頭")
        try:
            values = validate_params(spec, params or {})
        except BatchParamError as error:
            raise AdminJobValidationError(str(error)) from error

        key = self.definitions.create(
            script=spec.module,
            params=values,
            label=label,
            description=description,
            runner=spec.runner,
            estimated_seconds=estimated_seconds,
            # 資料庫可以比上限小，但不能超過。
            timeout_seconds=min(timeout_seconds, spec.timeout_seconds),
            default_every_minutes=default_every_minutes,
            danger=spec.danger,
            created_by=admin_id,
        )
        if key is None:  # pragma: no cover - 序列配發失敗才會發生
            raise AdminJobConflictError("任務建立失敗，請稍後再試")

        self._audit(
            "admin.job.definition.create",
            admin_id=admin_id,
            ip=ip,
            target_id=str(key),
            detail={
                "script": spec.module,
                "params": values,
                "runner": spec.runner,
            },
        )
        self.uow.commit()

        definition = self._definitions().get(key)
        if definition is None:  # pragma: no cover - 剛建立的資料一定查得到
            raise AdminJobNotFoundError("找不到這個任務")
        return self._definition_info(
            definition,
            schedule=self.jobs.get_schedule(key),
            last_job=None,
            now=now or datetime.now(timezone.utc),
        )

    def update_definition(
        self,
        key: int,
        *,
        label: str | None = None,
        description: str | None = None,
        timeout_seconds: int | None = None,
        default_every_minutes: int | None = None,
        enabled: bool | None = None,
        admin_id: int | None,
        params: dict | None = None,
        ip: str | None = None,
        now: datetime | None = None,
    ) -> AdminJobDefinitionInfo:
        """調整參數、名稱、說明、逾時、預設間隔與啟停；模組不可改。"""

        row = self.definitions.get(key)
        if row is None:
            raise AdminJobNotFoundError("找不到這個任務")

        spec = resolve_spec(row.script)
        if spec is None:
            raise AdminJobValidationError("這支腳本已不在批次目錄，請先更新程式碼")
        values = None if params is None else params
        if values is not None:
            try:
                values = validate_params(spec, values)
            except BatchParamError as error:
                raise AdminJobValidationError(str(error)) from error

        if timeout_seconds is not None and timeout_seconds > spec.timeout_seconds:
            raise AdminJobValidationError(f"逾時不可超過 {spec.timeout_seconds} 秒")

        updated = self.definitions.update(
            key,
            params=values,
            label=label,
            description=description,
            timeout_seconds=timeout_seconds,
            default_every_minutes=default_every_minutes,
            enabled=enabled,
            updated_by=admin_id,
        )
        if not updated:  # pragma: no cover - 剛查到的資料一定會更新
            raise AdminJobNotFoundError("找不到這個任務")

        self._audit(
            "admin.job.definition.update",
            admin_id=admin_id,
            ip=ip,
            target_id=str(key),
            detail={
                "before": {
                    "params": row.params,
                    "label": row.label,
                    "description": row.description,
                    "timeout_seconds": row.timeout_seconds,
                    "default_every_minutes": row.default_every_minutes,
                    "enabled": row.enabled,
                },
                "after": {
                    "params": values if values is not None else row.params,
                    "label": label if label is not None else row.label,
                    "description": (
                        description if description is not None else row.description
                    ),
                    "timeout_seconds": (
                        timeout_seconds
                        if timeout_seconds is not None
                        else row.timeout_seconds
                    ),
                    "default_every_minutes": (
                        default_every_minutes
                        if default_every_minutes is not None
                        else row.default_every_minutes
                    ),
                    "enabled": enabled if enabled is not None else row.enabled,
                },
            },
        )
        self.uow.commit()

        definition = self._definitions().get(key)
        if definition is None:  # pragma: no cover
            raise AdminJobNotFoundError("找不到這個任務")
        return self._definition_info(
            definition,
            schedule=self.jobs.get_schedule(key),
            last_job=None,
            now=now or datetime.now(timezone.utc),
        )

    def set_trigger(
        self,
        key: int,
        *,
        source: int | None,
        condition: str = "success",
        admin_id: int | None,
        ip: str | None = None,
        now: datetime | None = None,
    ) -> AdminJobDefinitionInfo:
        """設定或清除這個任務的前置（最多一個）。

        `source=None` 表示沒有前置：只能手動或排程觸發。
        """

        row = self.definitions.get(key)
        if row is None:
            raise AdminJobNotFoundError("找不到這個任務")
        if condition not in ("success", "failure", "always"):
            raise AdminJobValidationError("前置條件只能是 success／failure／always")

        if source is not None:
            if source == key:
                raise AdminJobValidationError("任務不能以自己為前置")
            if self.definitions.get(source) is None:
                raise AdminJobValidationError(f"找不到前置任務：{source}")
            if self._reaches(key, source):
                raise AdminJobValidationError("前置設定會造成循環，請調整")

        current = self.definitions.trigger_of(key)
        before = (
            None
            if current is None
            else {"key": current.from_key, "condition": current.condition}
        )
        self.definitions.set_trigger(key, source, condition)
        self._audit(
            "admin.job.definition.trigger",
            admin_id=admin_id,
            ip=ip,
            target_id=str(key),
            detail={
                "before": before,
                "after": (
                    None
                    if source is None
                    else {"key": source, "condition": condition}
                ),
            },
        )
        self.uow.commit()

        definition = self._definitions().get(key)
        if definition is None:  # pragma: no cover
            raise AdminJobNotFoundError("找不到這個任務")
        return self._definition_info(
            definition,
            schedule=self.jobs.get_schedule(key),
            last_job=None,
            now=now or datetime.now(timezone.utc),
        )

    def _reaches(self, start: int, target: int) -> bool:
        """從 `start` 沿著「完成後觸發誰」往下走，會不會走到 `target`。"""

        graph: dict[int, set[int]] = {}
        for edge in self.definitions.list_edges():
            graph.setdefault(edge.from_key, set()).add(edge.to_key)

        stack = [start]
        visited: set[int] = set()
        while stack:
            node = stack.pop()
            if node == target:
                return True
            if node in visited:
                continue
            visited.add(node)
            stack.extend(graph.get(node, ()))
        return False

    # ---- 失敗通知收件人 ----

    def add_notification(
        self,
        key: int,
        *,
        email: str,
        admin_id: int | None,
        ip: str | None = None,
        now: datetime | None = None,
    ) -> AdminJobDefinitionInfo:
        definition = self._definitions().get(key)
        if definition is None:
            raise AdminJobNotFoundError("找不到這個任務")

        normalized = email.strip().lower()
        created = self.notifications.add(
            job_key=key, email=normalized, created_by=admin_id
        )
        if not created:
            raise AdminJobConflictError("這個任務已經有這個通知信箱")

        self._audit(
            "admin.job.notification.add",
            admin_id=admin_id,
            ip=ip,
            target_id=str(key),
            detail={"email": normalized},
        )
        self.uow.commit()
        return self._definition_info(
            definition,
            schedule=self.jobs.get_schedule(key),
            last_job=None,
            now=now or datetime.now(timezone.utc),
        )

    def set_notification_enabled(
        self,
        key: int,
        *,
        email: str,
        enabled: bool,
        admin_id: int | None,
        ip: str | None = None,
        now: datetime | None = None,
    ) -> AdminJobDefinitionInfo:
        definition = self._definitions().get(key)
        if definition is None:
            raise AdminJobNotFoundError("找不到這個任務")

        normalized = email.strip().lower()
        if not self.notifications.set_enabled(
            job_key=key, email=normalized, enabled=enabled
        ):
            raise AdminJobNotFoundError("找不到這個通知信箱")

        self._audit(
            "admin.job.notification.toggle",
            admin_id=admin_id,
            ip=ip,
            target_id=str(key),
            detail={"email": normalized, "enabled": enabled},
        )
        self.uow.commit()
        return self._definition_info(
            definition,
            schedule=self.jobs.get_schedule(key),
            last_job=None,
            now=now or datetime.now(timezone.utc),
        )

    def remove_notification(
        self,
        key: int,
        *,
        email: str,
        admin_id: int | None,
        ip: str | None = None,
        now: datetime | None = None,
    ) -> AdminJobDefinitionInfo:
        definition = self._definitions().get(key)
        if definition is None:
            raise AdminJobNotFoundError("找不到這個任務")

        normalized = email.strip().lower()
        if not self.notifications.delete(job_key=key, email=normalized):
            raise AdminJobNotFoundError("找不到這個通知信箱")

        self._audit(
            "admin.job.notification.remove",
            admin_id=admin_id,
            ip=ip,
            target_id=str(key),
            detail={"email": normalized},
        )
        self.uow.commit()
        return self._definition_info(
            definition,
            schedule=self.jobs.get_schedule(key),
            last_job=None,
            now=now or datetime.now(timezone.utc),
        )

    def send_test_notification(
        self,
        key: int,
        *,
        email: str,
        admin_id: int | None,
        ip: str | None = None,
    ) -> None:
        """寄一封測試信到清單上的某個信箱（不走冷卻、不改任何狀態）。"""

        definition = self._definitions().get(key)
        if definition is None:
            raise AdminJobNotFoundError("找不到這個任務")

        normalized = email.strip().lower()
        known = {
            row.email for row in self.notifications.list_for_job(key)
        }
        if normalized not in known:
            raise AdminJobNotFoundError("這個信箱不在通知清單裡")

        if not (self.settings.smtp_host and self.settings.smtp_from_email):
            raise AdminJobValidationError("SMTP 尚未設定，無法寄信")

        subject, body = build_test_alert(
            definition=definition, base_url=self.settings.admin_base_url
        )
        try:
            self.mail.send(email=normalized, subject=subject, body=body)
        except MailDeliveryError as error:
            raise AdminJobValidationError(f"寄送失敗：{error}") from error

        self._audit(
            "admin.job.notification.test",
            admin_id=admin_id,
            ip=ip,
            target_id=str(key),
            detail={"email": normalized},
        )
        self.uow.commit()

    def update_notification_settings(
        self,
        key: int,
        *,
        alert_cooldown_minutes: int | None,
        admin_id: int | None,
        ip: str | None = None,
        now: datetime | None = None,
    ) -> AdminJobDefinitionInfo:
        """設定這個任務的通知冷卻分鐘數；`None` = 跟隨全域設定。"""

        definition = self._definitions().get(key)
        if definition is None:
            raise AdminJobNotFoundError("找不到這個任務")

        if alert_cooldown_minutes is not None and not (
            0 <= alert_cooldown_minutes <= 1440
        ):
            raise AdminJobValidationError("冷卻時間必須介於 0 與 1440 分鐘")

        self.definitions.set_alert_cooldown(key, alert_cooldown_minutes)
        self._audit(
            "admin.job.notification.settings",
            admin_id=admin_id,
            ip=ip,
            target_id=str(key),
            detail={"alert_cooldown_minutes": alert_cooldown_minutes},
        )
        self.uow.commit()

        refreshed = self._definitions().get(key)
        if refreshed is None:  # pragma: no cover
            raise AdminJobNotFoundError("找不到這個任務")
        return self._definition_info(
            refreshed,
            schedule=self.jobs.get_schedule(key),
            last_job=None,
            now=now or datetime.now(timezone.utc),
        )

    def delete_definition(
        self,
        key: int,
        *,
        admin_id: int | None,
        ip: str | None = None,
    ) -> None:
        """刪除任務定義（含它的排程）；歷史執行紀錄保留。"""

        row = self.definitions.get(key)
        if row is None:
            raise AdminJobNotFoundError("找不到這個任務")
        if self.jobs.has_active_job(key):
            raise AdminJobConflictError("任務正在排隊或執行中，請先取消")

        schedule = self.jobs.get_schedule(key)
        self.jobs.delete_schedule(key)
        self.definitions.delete(key)

        self._audit(
            "admin.job.definition.delete",
            admin_id=admin_id,
            ip=ip,
            target_id=str(key),
            detail={
                "label": row.label,
                "script": row.script,
                "params": row.params,
                "runner": row.runner,
                "timeout_seconds": row.timeout_seconds,
                "default_every_minutes": row.default_every_minutes,
                "schedule": None if schedule is None else _schedule_snapshot(schedule),
            },
        )
        self.uow.commit()

    def update_schedule(
        self,
        key: int,
        *,
        enabled: bool,
        kind: str,
        every_minutes: int | None,
        recurrence: dict | None,
        admin_id: int | None,
        ip: str | None = None,
        now: datetime | None = None,
    ) -> AdminJobDefinitionInfo:
        """設定排程。啟用時立刻算出下一次（`interval` 就是現在）。"""

        definition = self._definitions().get(key)
        if definition is None:
            raise AdminJobNotFoundError("找不到這個任務")

        current = now or datetime.now(timezone.utc)
        stored_kind, stored_every, stored_recurrence = _validate_schedule(
            kind, every_minutes, recurrence
        )

        next_at: datetime | None = None
        if enabled:
            next_at = next_run_at(
                kind=stored_kind,
                every_minutes=stored_every,
                recurrence=stored_recurrence,
                after=current,
            )
            if next_at is None:
                raise AdminJobValidationError("這個組合永遠不會執行，請調整月或日")

        previous = self.jobs.get_schedule(key)
        self.jobs.upsert_schedule(
            job_key=key,
            enabled=enabled,
            kind=stored_kind,
            every_minutes=stored_every,
            recurrence=stored_recurrence,
            next_run_at=next_at,
            updated_by=admin_id,
        )
        self._audit(
            "admin.job.schedule",
            admin_id=admin_id,
            ip=ip,
            target_id=str(key),
            detail={
                "enabled": enabled,
                "kind": stored_kind,
                "every_minutes": stored_every,
                "recurrence": stored_recurrence,
                "before": None if previous is None else _schedule_snapshot(previous),
            },
        )
        self.uow.commit()

        schedule = self.jobs.get_schedule(key)
        return self._definition_info(
            definition, schedule=schedule, last_job=None, now=current
        )

    def preview_schedule(
        self,
        *,
        kind: str,
        every_minutes: int | None,
        recurrence: dict | None,
        count: int = 3,
        now: datetime | None = None,
    ) -> AdminJobSchedulePreviewResponse:
        """存檔前的預覽；參數不合法時回 `warning` 而不是錯誤。"""

        current = now or datetime.now(timezone.utc)
        try:
            stored_kind, stored_every, stored_recurrence = _validate_schedule(
                kind, every_minutes, recurrence
            )
        except AdminJobValidationError as error:
            return AdminJobSchedulePreviewResponse(
                next_runs=[], warning=str(error)
            )

        runs = upcoming(
            kind=stored_kind,
            every_minutes=stored_every,
            recurrence=stored_recurrence,
            after=current,
            count=count,
        )
        return AdminJobSchedulePreviewResponse(
            next_runs=runs,
            warning=None if runs else "這個組合永遠不會執行，請調整月或日",
        )

    # ---- 組裝 ----

    def _definitions(self) -> dict[str, JobDefinition]:
        return load_definitions(self.definitions)

    def _worker_online(self, runner: str) -> bool:
        """該 runner 是否有心跳還有效的 worker。"""

        current = datetime.now(timezone.utc)
        for worker in self.jobs.list_workers():
            if worker.runner != runner:
                continue
            seen = _as_utc(worker.last_seen_at)
            if seen is None:
                continue
            if (current - seen).total_seconds() <= self.settings.admin_job_offline_seconds:
                return True
        return False

    def _notifications_for(self, job_key: int) -> list[AdminJobNotificationInfo]:
        return [
            AdminJobNotificationInfo(email=row.email, enabled=row.enabled)
            for row in self.notifications.list_for_job(job_key)
        ]

    def _definition_info(
        self,
        definition: JobDefinition,
        *,
        schedule: AdminJobSchedule | None,
        last_job: AdminJob | None,
        now: datetime,
        notifications: list[AdminJobNotificationInfo] | None = None,
        trigger_edge=_UNSET,
    ) -> AdminJobDefinitionInfo:
        edge = (
            self.definitions.trigger_of(definition.key)
            if trigger_edge is _UNSET
            else trigger_edge
        )
        return AdminJobDefinitionInfo(
            key=definition.key,
            label=definition.label,
            description=definition.description,
            script=definition.script,
            params=definition.params,
            params_error=definition.params_error,
            command=command_preview(definition.spec, definition.params),
            runner=definition.runner,
            estimated_seconds=definition.estimated_seconds,
            timeout_seconds=definition.timeout_seconds,
            cancellable=definition.cancellable,
            danger=definition.danger,
            enabled=definition.enabled,
            alert_cooldown_minutes=definition.alert_cooldown_minutes,
            schedule=AdminJobScheduleInfo(
                enabled=bool(schedule.enabled) if schedule else False,
                kind=schedule.kind if schedule else KIND_INTERVAL,
                every_minutes=(
                    schedule.every_minutes
                    if schedule
                    else definition.default_every_minutes
                ),
                recurrence=(
                    AdminRecurrence(**schedule.recurrence)
                    if schedule and schedule.recurrence
                    else None
                ),
                next_run_at=schedule.next_run_at if schedule else None,
                last_enqueued_at=schedule.last_enqueued_at if schedule else None,
            ),
            last_job=(
                self._job_info(last_job, now=now, labels={definition.key: definition.label})
                if last_job
                else None
            ),
            trigger=(
                AdminJobEdgeInfo(key=edge.from_key, condition=edge.condition)
                if edge is not None
                else None
            ),
            notifications=notifications
            if notifications is not None
            else self._notifications_for(definition.key),
        )

    def _job_info(
        self,
        job: AdminJob,
        *,
        now: datetime | None = None,
        labels: dict[str, str] | None = None,
    ) -> AdminJobInfo:
        current = now or datetime.now(timezone.utc)
        started = _as_utc(job.started_at)
        finished = _as_utc(job.finished_at)
        # 執行中也要顯示「已經跑多久」。
        end = finished or (current if job.status == "running" else None)
        duration = (
            round((end - started).total_seconds(), 1)
            if started is not None and end is not None
            else None
        )
        label = (labels or {}).get(job.job_key)
        return AdminJobInfo(
            id=job.job_id,
            key=job.job_key,
            label=label or str(job.job_key),
            status=job.status,  # type: ignore[arg-type]
            runner=job.runner,
            requested_at=_as_utc(job.requested_at) or current,
            started_at=started,
            finished_at=finished,
            duration_seconds=duration,
            exit_code=job.exit_code,
            message=job.message,
            worker_id=job.worker_id,
            params=getattr(job, "params", None) or {},
            triggered_by_job_id=getattr(job, "triggered_by_job_id", None),
            chain_depth=getattr(job, "chain_depth", 0) or 0,
            cancel_requested=job.cancel_requested_at is not None,
            alert_sent_at=_as_utc(job.alert_sent_at),
            alert_error=job.alert_error,
            # 目錄裡已經沒有這個 key 時，歷史紀錄仍要看得出來。
            known=label is not None,
        )

    def _worker_info(self, worker: AdminWorker, *, now: datetime) -> AdminWorkerInfo:
        seen = _as_utc(worker.last_seen_at) or now
        seconds = round((now - seen).total_seconds(), 1)
        return AdminWorkerInfo(
            worker_id=worker.worker_id,
            runner=worker.runner,
            hostname=worker.hostname,
            pid=worker.pid,
            started_at=_as_utc(worker.started_at) or seen,
            last_seen_at=seen,
            online=seconds <= self.settings.admin_job_offline_seconds,
            seconds_since_seen=max(seconds, 0.0),
        )

    def _audit(
        self,
        action: str,
        *,
        admin_id: int | None,
        ip: str | None,
        target_id: str,
        detail: dict,
    ) -> None:
        self.audits.add(
            AdminAuditLog(
                admin_id=admin_id,
                action=action,
                target_type="admin_job",
                target_id=target_id,
                detail=detail,
                ip=ip,
            )
        )


def _validate_schedule(
    kind: str,
    every_minutes: int | None,
    recurrence: dict | None,
) -> tuple[str, int | None, dict | None]:
    """檢查排程欄位並回傳要存進資料庫的組合。

    兩種型態恰好一種有值，這裡是唯一的驗證點（`Recurrence` 也是唯一的
    規則來源），API 與預覽都走同一條路。
    """

    if kind == KIND_INTERVAL:
        if every_minutes is None:
            raise AdminJobValidationError("請設定間隔分鐘")
        return KIND_INTERVAL, every_minutes, None

    if kind != KIND_CALENDAR:
        raise AdminJobValidationError("不支援的排程種類")

    if recurrence is None:
        raise AdminJobValidationError("請選擇月、日、時、分")

    try:
        parsed = Recurrence.from_dict(recurrence)
    except ValueError as error:
        raise AdminJobValidationError(str(error)) from error

    return KIND_CALENDAR, None, parsed.to_dict()


def _schedule_snapshot(schedule: AdminJobSchedule) -> dict:
    """稽核用：修改前的樣子。"""

    return {
        "enabled": schedule.enabled,
        "kind": schedule.kind,
        "every_minutes": schedule.every_minutes,
        "recurrence": schedule.recurrence,
    }


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)
