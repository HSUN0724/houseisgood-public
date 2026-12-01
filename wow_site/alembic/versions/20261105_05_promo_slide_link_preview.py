"""promo_slide: optional image + description

只填網址時，圖片改由後端抓對方網站的分享圖；抓不到就顯示文字卡片，
所以 `storage_key` 可以是 NULL，另加卡片上的說明文字。

Revision ID: 20261105_05
Revises: 20261105_04
Create Date: 2026-11-05 17:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261105_05"
down_revision: Union[str, Sequence[str], None] = "20261105_04"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        "promo_slide", "storage_key", existing_type=sa.Text(), nullable=True, schema="wow"
    )
    op.add_column(
        "promo_slide",
        sa.Column("description", sa.String(length=200), nullable=True),
        schema="wow",
    )


def downgrade() -> None:
    # 文字卡片沒有圖可以補，降版前先刪掉。
    op.execute("DELETE FROM wow.promo_slide WHERE storage_key IS NULL")
    op.drop_column("promo_slide", "description", schema="wow")
    op.alter_column(
        "promo_slide", "storage_key", existing_type=sa.Text(), nullable=False, schema="wow"
    )
