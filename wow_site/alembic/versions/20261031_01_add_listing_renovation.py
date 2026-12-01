"""add listing_renovation

Revision ID: 20261031_01
Revises: 20261027_01
Create Date: 2026-10-31 15:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "20261031_01"
down_revision: Union[str, Sequence[str], None] = "20261027_01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """照片推估的裝潢等級。不設 lateterm.listing 外鍵（見 models/renovation.py）。"""

    op.create_table(
        "listing_renovation",
        sa.Column("listing_id", sa.BigInteger(), primary_key=True),
        sa.Column("tier", sa.Text(), nullable=False),
        sa.Column("p_basic", sa.Float(), nullable=False),
        sa.Column("p_standard", sa.Float(), nullable=False),
        sa.Column("p_premium", sa.Float(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column(
            "analyzed_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "tier IN ('basic', 'standard', 'premium')", name="ck_listing_renovation_tier"
        ),
        schema="wow",
    )
    op.create_index(
        "ix_listing_renovation_tier", "listing_renovation", ["tier"], schema="wow"
    )


def downgrade() -> None:
    op.drop_index("ix_listing_renovation_tier", table_name="listing_renovation", schema="wow")
    op.drop_table("listing_renovation", schema="wow")
