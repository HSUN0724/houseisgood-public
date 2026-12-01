"""add detection tables and house_facility.source

Revision ID: 20261021_01
Revises: 20261019_01
Create Date: 2026-10-21 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "20261021_01"
down_revision: Union[str, Sequence[str], None] = "20261019_01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """新增批次偵測的兩張表，並讓 `house_facility` 能區分標籤來源。"""

    # 1. 每次執行的參數與版本。換模型／換門檻就是新的 run，舊結果不會被覆蓋。
    op.create_table(
        "detection_run",
        sa.Column("run_id", sa.Text(), primary_key=True),
        sa.Column("model_id", sa.Text(), nullable=False),
        sa.Column("weights", sa.Text(), nullable=False),
        sa.Column("weights_sha256", sa.Text(), nullable=False),
        sa.Column("conf", sa.Float(), nullable=False),
        sa.Column(
            "imgsz", sa.SmallInteger(), nullable=False, server_default=sa.text("640")
        ),
        sa.Column("labels", postgresql.JSONB(), nullable=False),
        sa.Column("project_conf", postgresql.JSONB()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("conf > 0 AND conf < 1", name="ck_detection_run_conf"),
        sa.CheckConstraint("imgsz > 0", name="ck_detection_run_imgsz"),
        schema="wow",
    )

    # 2. 每張圖一列＝續跑檢查點。刻意不設 house_image 外鍵（見 models/detection.py）。
    op.create_table(
        "image_detection",
        sa.Column("run_id", sa.Text(), nullable=False),
        sa.Column("storage_key", sa.Text(), nullable=False),
        sa.Column("house_id", sa.BigInteger(), nullable=False),
        sa.Column("sort_order", sa.SmallInteger(), nullable=False),
        sa.Column(
            "status", sa.Text(), nullable=False, server_default=sa.text("'done'")
        ),
        sa.Column(
            "detections",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("width", sa.Integer()),
        sa.Column("height", sa.Integer()),
        sa.Column("inference_ms", sa.Integer()),
        sa.Column(
            "attempts", sa.SmallInteger(), nullable=False, server_default=sa.text("1")
        ),
        sa.Column("error", sa.Text()),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "status IN ('done', 'failed')", name="ck_image_detection_status"
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["wow.detection_run.run_id"],
            name="fk_image_detection_run",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("run_id", "storage_key", name="pk_image_detection"),
        schema="wow",
    )
    op.create_index(
        "ix_image_detection_run_house",
        "image_detection",
        ["run_id", "house_id"],
        schema="wow",
    )

    # 3. 標籤來源。既有 97k 列沿用預設值 'listing'。
    op.add_column(
        "house_facility",
        sa.Column(
            "source",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'listing'"),
        ),
        schema="wow",
    )
    op.create_check_constraint(
        "ck_house_facility_source",
        "house_facility",
        "source IN ('listing', 'vision')",
        schema="wow",
    )
    op.drop_constraint(
        "pk_house_facility", "house_facility", schema="wow", type_="primary"
    )
    op.create_primary_key(
        "pk_house_facility",
        "house_facility",
        ["house_id", "source", "sort_order"],
        schema="wow",
    )


def downgrade() -> None:
    """移除偵測結果與來源欄位。

    `vision` 列的 `sort_order` 與 `listing` 重疊，直接改回 `(house_id, sort_order)`
    會撞主鍵，因此先刪除 `source = 'vision'` 的列（明細表也會一併移除）。
    """

    op.execute("DELETE FROM wow.house_facility WHERE source = 'vision'")

    op.drop_constraint(
        "pk_house_facility", "house_facility", schema="wow", type_="primary"
    )
    op.create_primary_key(
        "pk_house_facility",
        "house_facility",
        ["house_id", "sort_order"],
        schema="wow",
    )
    op.drop_constraint(
        "ck_house_facility_source", "house_facility", schema="wow", type_="check"
    )
    op.drop_column("house_facility", "source", schema="wow")

    op.drop_index(
        "ix_image_detection_run_house", table_name="image_detection", schema="wow"
    )
    op.drop_table("image_detection", schema="wow")
    op.drop_table("detection_run", schema="wow")
