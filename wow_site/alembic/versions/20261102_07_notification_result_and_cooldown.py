"""notification result and per-job cooldown

Revision ID: 20261102_07
Revises: 20261102_06
Create Date: 2026-11-03 00:30:00.000000

Phase 7 收尾：

* `wow.admin_job` 記下通知寄送結果（`alert_sent_at`／`alert_error`），後台
  直接看得到「已於 22:29 通知」，不必翻 worker 的 log。
* `wow.admin_job_definition.alert_cooldown_minutes` 讓每個任務可以覆寫冷卻
  時間（NULL = 跟隨全域 `ADMIN_JOB_ALERT_COOLDOWN_MINUTES`）。
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "20261102_07"
down_revision: Union[str, Sequence[str], None] = "20261102_06"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "admin_job",
        sa.Column("alert_sent_at", sa.DateTime(timezone=True)),
        schema="wow",
    )
    op.add_column(
        "admin_job",
        sa.Column("alert_error", sa.Text()),
        schema="wow",
    )

    op.add_column(
        "admin_job_definition",
        sa.Column("alert_cooldown_minutes", sa.Integer()),
        schema="wow",
    )
    op.create_check_constraint(
        "ck_admin_job_definition_alert_cooldown",
        "admin_job_definition",
        "alert_cooldown_minutes IS NULL"
        " OR (alert_cooldown_minutes >= 0 AND alert_cooldown_minutes <= 1440)",
        schema="wow",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_admin_job_definition_alert_cooldown",
        "admin_job_definition",
        schema="wow",
        type_="check",
    )
    op.drop_column("admin_job_definition", "alert_cooldown_minutes", schema="wow")
    op.drop_column("admin_job", "alert_error", schema="wow")
    op.drop_column("admin_job", "alert_sent_at", schema="wow")
