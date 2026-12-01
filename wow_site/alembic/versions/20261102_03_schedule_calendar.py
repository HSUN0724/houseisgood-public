"""add calendar schedules to admin job

Revision ID: 20261102_03
Revises: 20261102_02
Create Date: 2026-11-02 21:00:00.000000

排程從「每 N 分鐘」擴充為也能指定「月／日／時／分」。

* `kind`：`interval` 或 `calendar`。
* `recurrence`：只有 `calendar` 使用，形如
  `{"months": [11], "days": [1], "hours": [3], "minutes": [0]}`。
  空陣列代表「不限制」。用 JSONB 而不是四個陣列欄位，之後要加「星期」或
  「只跑一次」不必再寫 migration。

兩種型態恰好一種有值，由 CHECK 約束保證。
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "20261102_03"
down_revision: Union[str, Sequence[str], None] = "20261102_02"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "admin_job_schedule",
        sa.Column(
            "kind",
            sa.String(16),
            nullable=False,
            server_default=sa.text("'interval'"),
        ),
        schema="wow",
    )
    op.add_column(
        "admin_job_schedule",
        sa.Column("recurrence", postgresql.JSONB(), nullable=True),
        schema="wow",
    )

    # interval 才有 every_minutes；calendar 時為 NULL。
    op.alter_column(
        "admin_job_schedule",
        "every_minutes",
        existing_type=sa.Integer(),
        nullable=True,
        schema="wow",
    )

    op.drop_constraint(
        "ck_admin_job_schedule_every_minutes",
        "admin_job_schedule",
        schema="wow",
        type_="check",
    )
    op.create_check_constraint(
        "ck_admin_job_schedule_every_minutes",
        "admin_job_schedule",
        "every_minutes IS NULL OR (every_minutes >= 1 AND every_minutes <= 1440)",
        schema="wow",
    )
    op.create_check_constraint(
        "ck_admin_job_schedule_kind",
        "admin_job_schedule",
        "kind IN ('interval', 'calendar')",
        schema="wow",
    )
    op.create_check_constraint(
        "ck_admin_job_schedule_payload",
        "admin_job_schedule",
        "(kind = 'interval' AND every_minutes IS NOT NULL AND recurrence IS NULL)"
        " OR (kind = 'calendar' AND every_minutes IS NULL AND recurrence IS NOT NULL)",
        schema="wow",
    )


def downgrade() -> None:
    # 回滾前先把 calendar 排程清掉，否則 every_minutes 無法設回 NOT NULL。
    op.execute(
        "delete from wow.admin_job_schedule where kind = 'calendar'"
    )
    op.drop_constraint(
        "ck_admin_job_schedule_payload", "admin_job_schedule", schema="wow"
    )
    op.drop_constraint("ck_admin_job_schedule_kind", "admin_job_schedule", schema="wow")
    op.drop_constraint(
        "ck_admin_job_schedule_every_minutes",
        "admin_job_schedule",
        schema="wow",
        type_="check",
    )
    op.create_check_constraint(
        "ck_admin_job_schedule_every_minutes",
        "admin_job_schedule",
        "every_minutes >= 1 AND every_minutes <= 1440",
        schema="wow",
    )
    op.alter_column(
        "admin_job_schedule",
        "every_minutes",
        existing_type=sa.Integer(),
        nullable=False,
        server_default=sa.text("60"),
        schema="wow",
    )
    op.drop_column("admin_job_schedule", "recurrence", schema="wow")
    op.drop_column("admin_job_schedule", "kind", schema="wow")
