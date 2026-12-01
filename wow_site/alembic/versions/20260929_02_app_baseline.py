"""`app` schema baseline。

`app` 是影像偵測與交通資料的輸出區，由 ML／ETL 流程寫入，原本不在 alembic
管理範圍。守衛式設計與 `lateterm` 相同：`app.image_detections` 已存在就直接
return，既有資料庫完全不動。

baseline DDL 見 `alembic/baseline/app.sql`，由 PROD 的 `pg_dump` 產生。
`image_rooms` 目前程式沒有用到，但它是 `app` schema 的一部分，一併納入以保持
結構完整（`scripts/sync_source_data.py` 沒有同步它）。
"""

from pathlib import Path

import sqlalchemy as sa
from alembic import context, op

revision = "20260929_02"
down_revision = "20260929_01"
branch_labels = None
depends_on = None

SQL_FILE = Path(__file__).resolve().parents[1] / "baseline" / "app.sql"


def upgrade() -> None:
    if context.is_offline_mode():
        op.execute("CREATE SCHEMA IF NOT EXISTS app")
        op.execute(SQL_FILE.read_text(encoding="utf-8"))
        return

    bind = op.get_bind()

    exists = bind.execute(
        sa.text("SELECT to_regclass('app.image_detections') IS NOT NULL")
    ).scalar()
    if exists:
        return

    bind.execute(sa.text("CREATE SCHEMA IF NOT EXISTS app"))
    bind.exec_driver_sql(SQL_FILE.read_text(encoding="utf-8"))


def downgrade() -> None:
    # baseline 不對既有資料庫反向刪表。
    pass
