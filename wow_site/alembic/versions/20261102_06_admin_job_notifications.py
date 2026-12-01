"""create admin job notifications

Revision ID: 20261102_06
Revises: 20261102_05
Create Date: 2026-11-02 23:30:00.000000

批次任務的失敗通知收件人，**每個任務各自一份**。

`job_key` 對 `wow.admin_job_definition` 設 `ON DELETE CASCADE`：任務刪除時
通知設定跟著消失，不會留下沒人用的 email。
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "20261102_06"
down_revision: Union[str, Sequence[str], None] = "20261102_05"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "admin_job_notification",
        sa.Column(
            "job_key",
            sa.Text(),
            sa.ForeignKey(
                "wow.admin_job_definition.job_key", ondelete="CASCADE"
            ),
            nullable=False,
        ),
        # 一律轉小寫儲存，避免同一個信箱出現兩次。
        sa.Column("email", sa.Text(), nullable=False),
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
        sa.PrimaryKeyConstraint("job_key", "email", name="pk_admin_job_notification"),
        schema="wow",
    )


def downgrade() -> None:
    op.drop_table("admin_job_notification", schema="wow")
