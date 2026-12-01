"""管理後台批次任務的資料庫模型。

三張表（見 `alembic/versions/20261102_02_create_admin_job_tables.py`）：

* :class:`AdminJob` —— 每一次執行。手動觸發與排程觸發都寫在這裡。
* :class:`AdminJobSchedule` —— 排程設定。骨架只支援「每 N 分鐘」。
* :class:`AdminWorker` —— worker 心跳。「有沒有在跑」必須看得出來，
  否則 worker 掛掉與沒有排程在畫面上分不出來。

任務目錄的「有哪些任務、用什麼參數值」在資料庫（`wow.admin_job_definition`），
但「能跑哪一支腳本、有哪些參數」由 `scripts/` 底下的檔案表頭決定
（`backend/jobs/batches.py`）：後台只能填值，不能寫指令。
"""

from __future__ import annotations

import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    PrimaryKeyConstraint,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.persistence.db.base import Base

# 一筆任務的生命週期：待辦 → 執行中 → 成功／失敗／取消。
JOB_STATUSES = ("pending", "running", "succeeded", "failed", "cancelled")

# 任務可以在哪些機器上執行。目前只有正式伺服器；Windows（GPU／591）之後再加。
JOB_RUNNERS = ("server", "windows")


class AdminJob(Base):
    """一次批次執行。"""

    __tablename__ = "admin_job"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'running', 'succeeded', 'failed', 'cancelled')",
            name="ck_admin_job_status",
        ),
        CheckConstraint(
            "runner IN ('server', 'windows')", name="ck_admin_job_runner"
        ),
        # 同一個任務同時只能有一筆待辦或執行中；排程撞上手動觸發時靠這個擋。
        Index(
            "admin_job_active_key_idx",
            "job_key",
            unique=True,
            postgresql_where=text("status IN ('pending', 'running')"),
        ),
        Index("admin_job_requested_at_idx", text("requested_at DESC")),
        Index(
            "admin_job_claim_idx",
            "runner",
            "status",
            "job_id",
            postgresql_where=text("status = 'pending'"),
        ),
    )

    job_id: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    #: 任務的流水號（`wow.admin_job_definition.job_key`）；定義被刪除後仍保留。
    job_key: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'pending'")
    )
    runner: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'server'")
    )
    #: 這次執行實際使用的參數（排入佇列時從定義快照，之後改定義不影響）。
    params: Mapped[dict] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    #: 由哪一筆任務接續觸發（手動／排程為 NULL）。
    triggered_by_job_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("wow.admin_job.job_id", ondelete="SET NULL")
    )
    #: 接續鏈的深度；用來擋失控的長鏈。
    chain_depth: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    requested_by: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("wow.admin_users.admin_id", ondelete="SET NULL"),
    )
    requested_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    started_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    finished_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    exit_code: Mapped[int | None] = mapped_column(Integer)
    message: Mapped[str | None] = mapped_column(Text)
    log_tail: Mapped[str | None] = mapped_column(Text)
    cancel_requested_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    # 失敗通知的寄送結果；沒寄（沒有收件人、冷卻中）時都是 NULL。
    alert_sent_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    alert_error: Mapped[str | None] = mapped_column(Text)
    worker_id: Mapped[str | None] = mapped_column(Text)


class AdminJobDefinition(Base):
    """後台管理的任務目錄。

    只存「用哪個腳本／動作、叫什麼名字、多久跑一次」；指令、`runner` 與逾時
    上限來自 `backend/jobs/scripts.py`（部署才能改），所以後台新增任務不會
    變成任意指令執行。
    """

    __tablename__ = "admin_job_definition"
    __table_args__ = (
        CheckConstraint(
            "runner IN ('server', 'windows')",
            name="ck_admin_job_definition_runner",
        ),
        CheckConstraint(
            "timeout_seconds >= 1", name="ck_admin_job_definition_timeout"
        ),
        CheckConstraint(
            "estimated_seconds >= 0", name="ck_admin_job_definition_estimated"
        ),
        CheckConstraint(
            "default_every_minutes >= 1 AND default_every_minutes <= 1440",
            name="ck_admin_job_definition_default_interval",
        ),
        CheckConstraint(
            "alert_cooldown_minutes IS NULL"
            " OR (alert_cooldown_minutes >= 0 AND alert_cooldown_minutes <= 1440)",
            name="ck_admin_job_definition_alert_cooldown",
        ),
    )

    #: 建立後不再修改：`wow.admin_job.job_key` 用它對應歷史紀錄。
    #: 由 `wow.admin_job_definition_key_seq` 配發。
    job_key: Mapped[int] = mapped_column(Integer, primary_key=True)
    #: 模組路徑，例如 `scripts.demo_job`；必須在 `scripts/` 內且有表頭。
    script: Mapped[str] = mapped_column(Text, nullable=False)
    #: 參數值；欄位與型別由腳本表頭決定。
    params: Mapped[dict] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    label: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("''")
    )
    runner: Mapped[str] = mapped_column(String(16), nullable=False)
    estimated_seconds: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("60")
    )
    timeout_seconds: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("600")
    )
    default_every_minutes: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("60")
    )
    # 覆寫失敗通知的冷卻分鐘數；NULL = 跟隨全域設定。
    alert_cooldown_minutes: Mapped[int | None] = mapped_column(Integer)
    danger: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    created_by: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("wow.admin_users.admin_id", ondelete="SET NULL"),
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_by: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("wow.admin_users.admin_id", ondelete="SET NULL"),
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AdminJobSchedule(Base):
    """任務的排程設定；一個任務最多一筆。

    `kind` 決定哪一組欄位有值：

    * `interval`：`every_minutes`（每隔 N 分鐘）。
    * `calendar`：`recurrence`（月／日／時／分；空集合代表不限制）。
    """

    __tablename__ = "admin_job_schedule"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('interval', 'calendar')", name="ck_admin_job_schedule_kind"
        ),
        CheckConstraint(
            "every_minutes IS NULL OR (every_minutes >= 1 AND every_minutes <= 1440)",
            name="ck_admin_job_schedule_every_minutes",
        ),
        CheckConstraint(
            "(kind = 'interval' AND every_minutes IS NOT NULL AND recurrence IS NULL)"
            " OR (kind = 'calendar' AND every_minutes IS NULL AND recurrence IS NOT NULL)",
            name="ck_admin_job_schedule_payload",
        ),
        CheckConstraint(
            "enabled = false OR next_run_at IS NOT NULL",
            name="ck_admin_job_schedule_next_run",
        ),
        Index(
            "admin_job_schedule_due_idx",
            "next_run_at",
            postgresql_where=text("enabled"),
        ),
    )

    job_key: Mapped[int] = mapped_column(Integer, primary_key=True)
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    kind: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'interval'")
    )
    every_minutes: Mapped[int | None] = mapped_column(Integer)
    # `none_as_null=True`：interval 排程要存成 SQL NULL，而不是 JSON 的 `null`，
    # 否則 `recurrence IS NULL` 的 CHECK 約束會失敗。
    recurrence: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    next_run_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    last_enqueued_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    updated_by: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("wow.admin_users.admin_id", ondelete="SET NULL"),
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AdminJobNotification(Base):
    """某個任務的失敗通知收件人（每個任務各自一份）。"""

    __tablename__ = "admin_job_notification"
    __table_args__ = (
        PrimaryKeyConstraint("job_key", "email", name="pk_admin_job_notification"),
    )

    job_key: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("wow.admin_job_definition.job_key", ondelete="CASCADE"),
        nullable=False,
    )
    # 一律轉小寫。
    email: Mapped[str] = mapped_column(Text, nullable=False)
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    created_by: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("wow.admin_users.admin_id", ondelete="SET NULL"),
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AdminWorker(Base):
    """worker 的心跳；離開超過門檻就視為離線。"""

    __tablename__ = "admin_worker"
    __table_args__ = (
        CheckConstraint(
            "runner IN ('server', 'windows')", name="ck_admin_worker_runner"
        ),
    )

    worker_id: Mapped[str] = mapped_column(Text, primary_key=True)
    runner: Mapped[str] = mapped_column(String(16), nullable=False)
    hostname: Mapped[str] = mapped_column(Text, nullable=False)
    pid: Mapped[int | None] = mapped_column(Integer)
    started_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_seen_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AdminJobEdge(Base):
    """前置關係：`from_key` 完成且符合 `condition` 時，排入 `to_key`。

    關係在「被觸發的任務」（`to_key`）身上設定，而且**最多一個前置**
    （`uq_admin_job_edge_to`）。刪除任務定義時邊會一起消失（ON DELETE
    CASCADE）；循環在服務層就擋掉，`from_key <> to_key` 只是最後一道防線。
    """

    __tablename__ = "admin_job_edge"
    __table_args__ = (
        CheckConstraint("from_key <> to_key", name="ck_admin_job_edge_not_self"),
        CheckConstraint(
            "condition IN ('success', 'failure', 'always')",
            name="ck_admin_job_edge_condition",
        ),
        PrimaryKeyConstraint("from_key", "to_key", name="pk_admin_job_edge"),
        # 一個任務最多一個前置；A 仍可觸發多個後續。
        UniqueConstraint("to_key", name="uq_admin_job_edge_to"),
    )

    from_key: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("wow.admin_job_definition.job_key", ondelete="CASCADE"),
    )
    to_key: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("wow.admin_job_definition.job_key", ondelete="CASCADE"),
    )
    condition: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'success'")
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
