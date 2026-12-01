"""關鍵字查詢的 bigram 索引（`wow.listing_bigram`）。

把 `title` 與 `description` 的相異二字組合先算好，查詢時用 GIN 的 `@>`。

* 2 字關鍵字：`bigrams @> ARRAY['採光']` 就是精確結果。
* 3 字以上：先取所有 bigram 的交集（超集），再用 `ILIKE` 驗證。

Revision ID: 20261106_03
Revises: 20261106_02
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "20261106_03"
down_revision: Union[str, Sequence[str], None] = "20261106_02"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "listing_bigram",
        sa.Column("listing_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "bigrams", postgresql.ARRAY(sa.Text()), nullable=False
        ),
        sa.PrimaryKeyConstraint("listing_id", name="pk_listing_bigram"),
        schema="wow",
    )
    op.create_index(
        "ix_listing_bigram_gin",
        "listing_bigram",
        ["bigrams"],
        schema="wow",
        postgresql_using="gin",
    )
    # 既有資料回填；之後由同步腳本在每次載入後重建（見 sync_source_data.py）。
    op.execute(
        """
        INSERT INTO wow.listing_bigram (listing_id, bigrams)
        SELECT l.id, (
            SELECT array_agg(DISTINCT substr(t, i, 2))
            FROM (
                VALUES (lower(coalesce(l.title, ''))),
                       (lower(coalesce(l.description, '')))
            ) AS v(t)
            CROSS JOIN LATERAL generate_series(1, greatest(length(t) - 1, 0)) AS i
        )
        FROM lateterm.listing AS l
        """
    )


def downgrade() -> None:
    op.drop_index(
        "ix_listing_bigram_gin", table_name="listing_bigram", schema="wow"
    )
    op.drop_table("listing_bigram", schema="wow")
