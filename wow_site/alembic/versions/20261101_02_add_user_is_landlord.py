"""Add self-selected landlord flag to users.

Revision ID: 20261101_02
Revises: 20261102_07
"""

from alembic import op
import sqlalchemy as sa

revision = "20261101_02"
# 接續共用資料庫已套用的版本，只新增會員的房東欄位。
down_revision = "20261102_07"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # NOT NULL + DEFAULT false 讓原有會員保留為房客，不修改其他帳號資料。
    op.add_column(
        "users",
        sa.Column("is_landlord", sa.Boolean(), nullable=False, server_default=sa.false()),
        schema="wow",
    )


def downgrade() -> None:
    # 回退只移除新增欄位，會員表及帳號仍保留。
    op.drop_column("users", "is_landlord", schema="wow")
