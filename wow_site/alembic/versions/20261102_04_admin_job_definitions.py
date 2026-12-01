"""create admin job definitions

Revision ID: 20261102_04
Revises: 20261102_03
Create Date: 2026-11-02 22:00:00.000000

把任務目錄從程式碼搬到資料庫：後台可以新增任務，但只能從
`backend/jobs/scripts.py` 的「腳本＋動作」白名單挑，指令本身仍由程式碼決定，
因此不會變成任意指令執行。

同時把原本寫死在 `catalog.py` 的三個示範任務寫進來，升級後目錄不會變空。
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "20261102_04"
down_revision: Union[str, Sequence[str], None] = "20261102_03"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "admin_job_definition",
        # 建立後不再修改：wow.admin_job.job_key 靠它對應歷史紀錄。
        sa.Column("job_key", sa.Text(), primary_key=True),
        # 對應 backend/jobs/scripts.py 的 SCRIPTS[script].actions[action]。
        sa.Column("script", sa.Text(), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column(
            "description", sa.Text(), nullable=False, server_default=sa.text("''")
        ),
        # runner 由腳本決定，寫在這裡是為了查詢與顯示（不給後台改）。
        sa.Column("runner", sa.String(16), nullable=False),
        sa.Column(
            "estimated_seconds", sa.Integer(), nullable=False, server_default=sa.text("60")
        ),
        sa.Column(
            "timeout_seconds", sa.Integer(), nullable=False, server_default=sa.text("600")
        ),
        sa.Column(
            "default_every_minutes",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("60"),
        ),
        sa.Column(
            "danger", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column(
            "enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")
        ),
        sa.Column(
            "created_by",
            sa.BigInteger(),
            sa.ForeignKey("wow.admin_users.admin_id", ondelete="SET NULL"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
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
            "runner IN ('server', 'windows')",
            name="ck_admin_job_definition_runner",
        ),
        sa.CheckConstraint(
            "timeout_seconds >= 1", name="ck_admin_job_definition_timeout"
        ),
        sa.CheckConstraint(
            "estimated_seconds >= 0", name="ck_admin_job_definition_estimated"
        ),
        sa.CheckConstraint(
            "default_every_minutes >= 1 AND default_every_minutes <= 1440",
            name="ck_admin_job_definition_default_interval",
        ),
        schema="wow",
    )

    # 原本寫在 catalog.py 的三個示範任務；不塞的話升級後目錄會是空的。
    definitions = sa.table(
        "admin_job_definition",
        sa.column("job_key", sa.Text),
        sa.column("script", sa.Text),
        sa.column("action", sa.Text),
        sa.column("label", sa.Text),
        sa.column("description", sa.Text),
        sa.column("runner", sa.String),
        sa.column("estimated_seconds", sa.Integer),
        sa.column("timeout_seconds", sa.Integer),
        sa.column("default_every_minutes", sa.Integer),
        sa.column("danger", sa.Boolean),
        sa.column("enabled", sa.Boolean),
        schema="wow",
    )
    op.bulk_insert(
        definitions,
        [
            {
                "job_key": "demo.sleep",
                "script": "scripts.demo_job",
                "action": "sleep",
                "label": "示範任務（成功）",
                "description": "每秒印一行，共 10 行後成功結束。用來確認 worker、log 與狀態都正常。",
                "runner": "server",
                "estimated_seconds": 10,
                "timeout_seconds": 120,
                "default_every_minutes": 5,
                "danger": False,
                "enabled": True,
            },
            {
                "job_key": "demo.fail",
                "script": "scripts.demo_job",
                "action": "fail",
                "label": "示範任務（失敗）",
                "description": "跑 2 秒後以 exit code 3 結束。用來確認失敗訊息與 exit code 的顯示。",
                "runner": "server",
                "estimated_seconds": 2,
                "timeout_seconds": 60,
                "default_every_minutes": 60,
                "danger": False,
                "enabled": True,
            },
            {
                "job_key": "demo.long",
                "script": "scripts.demo_job",
                "action": "long",
                "label": "示範任務（長跑）",
                "description": "跑 60 秒。用來確認「執行中」、即時 log、取消與逾時。",
                "runner": "server",
                "estimated_seconds": 60,
                "timeout_seconds": 180,
                "default_every_minutes": 60,
                "danger": False,
                "enabled": True,
            },
        ],
    )


def downgrade() -> None:
    op.drop_table("admin_job_definition", schema="wow")
