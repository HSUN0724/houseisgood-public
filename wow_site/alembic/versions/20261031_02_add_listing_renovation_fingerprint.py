"""add listing_renovation.photos_fingerprint

Revision ID: 20261031_02
Revises: 20261031_01
Create Date: 2026-10-31 16:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "20261031_02"
down_revision: Union[str, Sequence[str], None] = "20261031_01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """房東換照片時要重新推估；可為 NULL，舊資料由批次腳本補上、不必重算。"""

    op.add_column(
        "listing_renovation",
        sa.Column("photos_fingerprint", sa.Text(), nullable=True),
        schema="wow",
    )


def downgrade() -> None:
    op.drop_column("listing_renovation", "photos_fingerprint", schema="wow")
