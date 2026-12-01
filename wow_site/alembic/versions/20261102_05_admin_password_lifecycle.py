"""add password lifecycle to admin users

Revision ID: 20261102_05
Revises: 20261102_04
Create Date: 2026-11-02 23:00:00.000000

管理員密碼生命週期：

* `must_change_password`：新帳號、被重設或被強制變更時為 true，登入後只能
  改密碼。
* `password_expires_at`：到期後同樣只能改密碼（與上面共用同一條路徑）。

既有帳號的處理：不強制改密碼（他們本來就知道自己的密碼），但從
`password_changed_at` 起算 90 天後過期。
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "20261102_05"
down_revision: Union[str, Sequence[str], None] = "20261102_04"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "admin_users",
        sa.Column(
            "must_change_password",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        schema="wow",
    )
    op.add_column(
        "admin_users",
        sa.Column("password_expires_at", sa.DateTime(timezone=True)),
        schema="wow",
    )

    # 既有帳號不強制變更，到期日從上次改密碼當天起算。
    op.execute(
        "update wow.admin_users"
        " set must_change_password = false,"
        "     password_expires_at = password_changed_at + interval '90 days'"
        " where must_change_password = true"
    )


def downgrade() -> None:
    op.drop_column("admin_users", "password_expires_at", schema="wow")
    op.drop_column("admin_users", "must_change_password", schema="wow")
