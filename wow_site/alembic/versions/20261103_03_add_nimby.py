"""add nimby

Revision ID: 20261103_03
Revises: 20261103_02
Create Date: 2026-11-03 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261103_03"
down_revision: Union[str, Sequence[str], None] = "20261103_02"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """嫌惡設施圖層（資料來源：NIMBY 資料夾的雙北開放資料）。"""

    op.create_table(
        "nimby",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("category", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("subtype", sa.Text(), nullable=False),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column("latitude", sa.Double(), nullable=False),
        sa.Column("longitude", sa.Double(), nullable=False),
        sa.Column(
            "refreshed_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id", name="pk_nimby"),
        schema="wow",
    )
    # PostGIS 型別以 raw SQL 建立，與 mrt_station.location 相同。
    op.execute(
        "ALTER TABLE wow.nimby ADD COLUMN location geography(Point, 4326)"
    )
    op.execute(
        "CREATE INDEX idx_nimby_location ON wow.nimby USING gist (location)"
    )
    op.execute("CREATE INDEX idx_nimby_category ON wow.nimby (category)")


def downgrade() -> None:
    op.drop_table("nimby", schema="wow")
