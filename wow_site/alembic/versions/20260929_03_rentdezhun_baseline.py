"""`rentdezhun` schema baseline（只有 `listing_enrichments`）。

`rentdezhun` 是爬蟲專案的加值欄位區。本專案只用到
`rentdezhun.listing_enrichments`（`scripts/sync_source_data.py` 會把它從 DEV
複製到 PROD），所以只納入這一張；DEV 上另外存在的 `snapshot_metadata` 沒有任何
程式引用，PROD 也沒有，故不納入。

守衛式設計：`rentdezhun.listing_enrichments` 已存在就直接 return。
這張表有 FK 指向 `lateterm.source_listings`，所以排在 `lateterm` baseline 之後。

baseline DDL 見 `alembic/baseline/rentdezhun.sql`。
"""

from pathlib import Path

import sqlalchemy as sa
from alembic import context, op

revision = "20260929_03"
down_revision = "20260929_02"
branch_labels = None
depends_on = None

SQL_FILE = Path(__file__).resolve().parents[1] / "baseline" / "rentdezhun.sql"


def upgrade() -> None:
    if context.is_offline_mode():
        op.execute("CREATE SCHEMA IF NOT EXISTS rentdezhun")
        op.execute(SQL_FILE.read_text(encoding="utf-8"))
        return

    bind = op.get_bind()

    exists = bind.execute(
        sa.text("SELECT to_regclass('rentdezhun.listing_enrichments') IS NOT NULL")
    ).scalar()
    if exists:
        return

    bind.execute(sa.text("CREATE SCHEMA IF NOT EXISTS rentdezhun"))
    bind.exec_driver_sql(SQL_FILE.read_text(encoding="utf-8"))


def downgrade() -> None:
    # baseline 不對既有資料庫反向刪表。
    pass
