"""create admin job tables

Revision ID: 20261102_02
Revises: 20261102_01
Create Date: 2026-11-02 18:00:00.000000

管理後台的批次任務：執行紀錄、排程與 worker 心跳。

設計理由見 `docs/design/admin.md` §9。三個重點：

* 不以 cron 排程：到期的排程由 worker 自己換算成待辦（`next_run_at`）。
* 同一個任務同時只能有一筆「待辦或執行中」——用 partial unique index 擋住，
  跨行程、跨機器都成立，不需要檔案鎖。
* worker 必須留下心跳：沒有心跳時，「worker 掛掉」與「沒有排程」在畫面上
  長得一模一樣。
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "20261102_02"
down_revision: Union[str, Sequence[str], None] = "20261102_01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


JOB_STATUSES = "('pending', 'running', 'succeeded', 'failed', 'cancelled')"
JOB_RUNNERS = "('server', 'windows')"


def upgrade() -> None:
    """新增任務紀錄、排程與 worker 心跳三張表。"""

    # 1. 每一次執行（手動觸發或排程觸發）都有一列。
    op.create_table(
        "admin_job",
        sa.Column(
            "job_id",
            sa.BigInteger(),
            sa.Identity(always=True),
            primary_key=True,
        ),
        # 對應 backend/jobs/catalog.py 的 key；不接受任意指令。
        sa.Column("job_key", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.String(16),
            nullable=False,
            server_default=sa.text("'pending'"),
        ),
        # 哪台機器該跑：worker 只領自己 runner 的任務。
        sa.Column(
            "runner",
            sa.String(16),
            nullable=False,
            server_default=sa.text("'server'"),
        ),
        # 預留給需要參數的任務；骨架的 demo 任務不用。
        sa.Column(
            "params",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        # 排程觸發時為 NULL（沒有「誰」可按）。
        sa.Column(
            "requested_by",
            sa.BigInteger(),
            sa.ForeignKey("wow.admin_users.admin_id", ondelete="SET NULL"),
        ),
        sa.Column(
            "requested_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("exit_code", sa.Integer()),
        # 失敗原因一句話，給畫面上的紅字用；詳細內容在 log_tail。
        sa.Column("message", sa.Text()),
        # 只留最後幾百行；完整輸出留在各機器上，不進資料庫。
        sa.Column("log_tail", sa.Text()),
        sa.Column("cancel_requested_at", sa.DateTime(timezone=True)),
        # 執行中的任務由哪個 worker 負責；worker 掛掉時靠它辨識孤兒任務。
        sa.Column("worker_id", sa.Text()),
        sa.CheckConstraint(
            f"status IN {JOB_STATUSES}", name="ck_admin_job_status"
        ),
        sa.CheckConstraint(f"runner IN {JOB_RUNNERS}", name="ck_admin_job_runner"),
        schema="wow",
    )

    # 同一個任務同時只能有一筆待辦或執行中（排程撞上手動觸發時直接用這個擋）。
    op.create_index(
        "admin_job_active_key_idx",
        "admin_job",
        ["job_key"],
        unique=True,
        schema="wow",
        postgresql_where=sa.text("status IN ('pending', 'running')"),
    )
    op.create_index(
        "admin_job_requested_at_idx",
        "admin_job",
        [sa.text("requested_at DESC")],
        schema="wow",
    )
    # worker 領任務時的查詢條件。
    op.create_index(
        "admin_job_claim_idx",
        "admin_job",
        ["runner", "status", "job_id"],
        schema="wow",
        postgresql_where=sa.text("status = 'pending'"),
    )

    # 2. 排程。骨架只支援「每 N 分鐘」。
    op.create_table(
        "admin_job_schedule",
        sa.Column("job_key", sa.Text(), primary_key=True),
        sa.Column(
            "enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column(
            "every_minutes", sa.Integer(), nullable=False, server_default=sa.text("60")
        ),
        # 到點後由 worker 換算成待辦；停用時為 NULL。
        sa.Column("next_run_at", sa.DateTime(timezone=True)),
        sa.Column("last_enqueued_at", sa.DateTime(timezone=True)),
        sa.Column(
            "updated_by",
            sa.BigInteger(),
            sa.ForeignKey("wow.admin_users.admin_id", ondelete="SET NULL"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "every_minutes >= 1 AND every_minutes <= 1440",
            name="ck_admin_job_schedule_every_minutes",
        ),
        # 啟用中的排程一定要有下次執行時間，否則永遠不會被撿到。
        sa.CheckConstraint(
            "enabled = false OR next_run_at IS NOT NULL",
            name="ck_admin_job_schedule_next_run",
        ),
        schema="wow",
    )

    op.create_index(
        "admin_job_schedule_due_idx",
        "admin_job_schedule",
        ["next_run_at"],
        schema="wow",
        postgresql_where=sa.text("enabled"),
    )

    # 3. worker 心跳。一段時間沒更新就視為離線。
    op.create_table(
        "admin_worker",
        sa.Column("worker_id", sa.Text(), primary_key=True),
        sa.Column("runner", sa.String(16), nullable=False),
        sa.Column("hostname", sa.Text(), nullable=False),
        sa.Column("pid", sa.Integer()),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(f"runner IN {JOB_RUNNERS}", name="ck_admin_worker_runner"),
        schema="wow",
    )


def downgrade() -> None:
    """移除批次任務相關的三張表。"""

    op.drop_table("admin_worker", schema="wow")
    op.drop_table("admin_job_schedule", schema="wow")
    op.drop_index("admin_job_claim_idx", table_name="admin_job", schema="wow")
    op.drop_index("admin_job_requested_at_idx", table_name="admin_job", schema="wow")
    op.drop_index("admin_job_active_key_idx", table_name="admin_job", schema="wow")
    op.drop_table("admin_job", schema="wow")
