"""影像偵測的去重標籤表（`wow.listing_detection`）。

原本搜尋每次都把 `app.image_detections`（443k 列）與
`wow.listing_photo_feature`（39k 列）UNION 起來再即時去重；相同
(listing_id, label) 只有 213,029 組，先收斂成每組一列（`confidence`
取最大值），查詢就變成小表上的索引掃描。

Revision ID: 20261106_02
Revises: 20261106_01
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261106_02"
down_revision: Union[str, Sequence[str], None] = "20261106_01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "listing_detection",
        sa.Column("listing_id", sa.BigInteger(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.PrimaryKeyConstraint(
            "listing_id", "label", name="pk_listing_detection"
        ),
        schema="wow",
    )
    op.create_index(
        "ix_listing_detection_label",
        "listing_detection",
        ["label", "listing_id"],
        schema="wow",
        postgresql_include=["confidence"],
    )
    # 既有資料回填；之後由同步腳本在每次載入後重建（見 sync_source_data.py）。
    op.execute(
        """
        INSERT INTO wow.listing_detection (listing_id, label, confidence)
        SELECT listing_id, label, max(confidence)
        FROM (
            SELECT listing_id, label, confidence FROM app.image_detections
            UNION ALL
            SELECT listing_id, label, confidence FROM wow.listing_photo_feature
        ) AS merged
        GROUP BY listing_id, label
        """
    )


def downgrade() -> None:
    op.drop_index(
        "ix_listing_detection_label",
        table_name="listing_detection",
        schema="wow",
    )
    op.drop_table("listing_detection", schema="wow")
