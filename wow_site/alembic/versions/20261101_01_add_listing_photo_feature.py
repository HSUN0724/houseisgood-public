"""add listing_photo_feature

Revision ID: 20261101_01
Revises: 20261031_03
Create Date: 2026-11-01 14:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "20261101_01"
down_revision: Union[str, Sequence[str], None] = "20261031_03"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """本站推估的照片特徵（目前為乾濕分離），格式同 app.image_detections。"""

    op.create_table(
        "listing_photo_feature",
        sa.Column("listing_id", sa.BigInteger(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column(
            "analyzed_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint(
            "listing_id", "position", "label", name="pk_listing_photo_feature"
        ),
        schema="wow",
    )
    op.create_index(
        "ix_listing_photo_feature_label",
        "listing_photo_feature",
        ["label", "listing_id"],
        schema="wow",
    )


def downgrade() -> None:
    op.drop_index(
        "ix_listing_photo_feature_label", table_name="listing_photo_feature", schema="wow"
    )
    op.drop_table("listing_photo_feature", schema="wow")
