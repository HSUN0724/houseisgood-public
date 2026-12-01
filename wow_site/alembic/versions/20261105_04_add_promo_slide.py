"""add promo_slide

搜尋頁篩選條件下方的推廣輪播。圖片存在物件儲存（`promo/` 前綴），這裡只存 key。

Revision ID: 20261105_04
Revises: 20261105_03
Create Date: 2026-11-05 15:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261105_04"
down_revision: Union[str, Sequence[str], None] = "20261105_03"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "promo_slide",
        sa.Column("promo_id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("title", sa.String(length=100), nullable=False),
        sa.Column("link_url", sa.String(length=500), nullable=True),
        sa.Column("storage_key", sa.Text(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("promo_id", name="pk_promo_slide"),
        sa.CheckConstraint(
            "ends_at IS NULL OR starts_at IS NULL OR ends_at > starts_at",
            name="ck_promo_slide_period",
        ),
        schema="wow",
    )


def downgrade() -> None:
    op.drop_table("promo_slide", schema="wow")
