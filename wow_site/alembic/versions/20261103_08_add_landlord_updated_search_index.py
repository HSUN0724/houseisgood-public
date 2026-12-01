"""加速公開房東房源依最後修改時間搜尋。"""

from alembic import op

revision = "20261103_08"
down_revision = "20261103_07"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_landlord_status_updated",
        "landlord_listing",
        ["status", "updated_at"],
        schema="wow",
    )


def downgrade() -> None:
    op.drop_index(
        "ix_landlord_status_updated",
        table_name="landlord_listing",
        schema="wow",
    )
