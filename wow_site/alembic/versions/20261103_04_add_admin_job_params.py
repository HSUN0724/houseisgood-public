"""批次任務改成「模組 + 參數」：新增 params，移除固定 action。

舊的 `action` 是白名單裡的一個固定 argv；現在參數由腳本表頭宣告，
後台只填值。既有的示範任務把 action 轉成 `mode` 參數。
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261103_04"
down_revision = "20261103_03"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "admin_job_definition",
        sa.Column(
            "params",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        schema="wow",
    )
    op.execute(
        """
        UPDATE wow.admin_job_definition
           SET params = jsonb_build_object('mode', action)
         WHERE script = 'scripts.demo_job'
        """
    )
    op.drop_column("admin_job_definition", "action", schema="wow")


def downgrade() -> None:
    op.add_column(
        "admin_job_definition",
        sa.Column(
            "action", sa.Text(), nullable=False, server_default=sa.text("'run'")
        ),
        schema="wow",
    )
    op.execute(
        """
        UPDATE wow.admin_job_definition
           SET action = COALESCE(params ->> 'mode', 'run')
        """
    )
    op.drop_column("admin_job_definition", "params", schema="wow")
