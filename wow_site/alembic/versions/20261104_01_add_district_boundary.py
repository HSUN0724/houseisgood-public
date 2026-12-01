"""add district boundary

Revision ID: 20261104_01
Revises: 20261103_08
Create Date: 2026-11-04 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "20261104_01"
down_revision: Union[str, Sequence[str], None] = "20261103_08"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """雙北行政區邊界，供助手查詢行政區內的 POI。"""

    op.create_table(
        "district_boundary",
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("city", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("name", name="pk_district_boundary"),
        schema="wow",
    )
    # PostGIS 型別以 raw SQL 建立，與 nimby.location 相同。
    op.execute(
        "ALTER TABLE wow.district_boundary "
        "ADD COLUMN geometry geometry(MultiPolygon, 4326) NOT NULL"
    )
    op.execute(
        "CREATE INDEX idx_district_boundary_geometry "
        "ON wow.district_boundary USING gist (geometry)"
    )


def downgrade() -> None:
    op.drop_table("district_boundary", schema="wow")
