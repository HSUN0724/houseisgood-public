"""add house_facility tag index for photo filters

Revision ID: 20261021_02
Revises: 20261021_01
Create Date: 2026-10-21 15:00:00.000000

"""

from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "20261021_02"
down_revision: Union[str, Sequence[str], None] = "20261021_01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """讓「照片偵測」的 EXISTS 能用索引，不必每次都掃整張 `house_facility`。"""

    op.create_index(
        "ix_house_facility_source_tag",
        "house_facility",
        ["source", "tag", "house_id"],
        schema="wow",
    )


def downgrade() -> None:
    op.drop_index(
        "ix_house_facility_source_tag",
        table_name="house_facility",
        schema="wow",
    )
