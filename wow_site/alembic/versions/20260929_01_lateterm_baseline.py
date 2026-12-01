"""`lateterm` schema baseline。

`lateterm` 由爬蟲／ETL 專案建立，長期沒有納入本專案的 alembic。這支
migration 把它的結構固定下來，之後的變更一律手寫 migration。

守衛式設計：PROD／DEV 已經有 `lateterm.listing`，這裡直接 return，完全不動
既有資料庫；只有空資料庫才會真的建出 schema。因此對現有環境而言，這支
migration 只是把版本往前推。

前置條件：`lateterm.mrt_stations.location` 是 PostGIS 的
`geography(Point, 4326)`，空資料庫必須先有 `postgis` 擴充，而且必須裝在
`lateterm`（baseline SQL 的型別名稱是 `lateterm.geography`）。`postgis` 不是
trusted extension，非 superuser 無法安裝，所以這裡只檢查並給出明確指示。

baseline DDL 見 `alembic/baseline/lateterm.sql`，由 PROD 的 `pg_dump` 產生。
"""

from pathlib import Path

import sqlalchemy as sa
from alembic import context, op

revision = "20260929_01"
down_revision = None
branch_labels = None
depends_on = None

SQL_FILE = Path(__file__).resolve().parents[1] / "baseline" / "lateterm.sql"


def _exists(bind, regclass: str) -> bool:
    return bool(
        bind.execute(
            sa.text("SELECT to_regclass(:name) IS NOT NULL"), {"name": regclass}
        ).scalar()
    )


def _postgis_schema(bind) -> str | None:
    return bind.execute(
        sa.text(
            "SELECT n.nspname FROM pg_extension e "
            "JOIN pg_namespace n ON n.oid = e.extnamespace "
            "WHERE e.extname = 'postgis'"
        )
    ).scalar()


def upgrade() -> None:
    # 離線模式（`alembic upgrade --sql`）無法查詢資料庫，直接輸出完整 DDL；
    # 守衛式檢查只在連線模式成立。PostGIS 的前置條件見本檔說明。
    if context.is_offline_mode():
        op.execute("CREATE SCHEMA IF NOT EXISTS lateterm")
        op.execute(SQL_FILE.read_text(encoding="utf-8"))
        return

    bind = op.get_bind()

    # 既有資料庫：schema 由 ETL 建立，這支 migration 不碰任何東西。
    if _exists(bind, "lateterm.listing"):
        return

    bind.execute(sa.text("CREATE SCHEMA IF NOT EXISTS lateterm"))

    schema = _postgis_schema(bind)
    if schema is None:
        is_superuser = (
            bind.execute(sa.text("SELECT current_setting('is_superuser')")).scalar()
            == "on"
        )
        if not is_superuser:
            raise RuntimeError(
                "lateterm baseline 需要 PostGIS（mrt_stations.location 是 geography）。"
                "postgis 不是 trusted extension，請先以 superuser 執行："
                "CREATE EXTENSION postgis SCHEMA lateterm;"
            )
        bind.execute(sa.text("CREATE EXTENSION postgis SCHEMA lateterm"))
    elif schema != "lateterm":
        raise RuntimeError(
            f"postgis 目前安裝在 {schema}，但 lateterm baseline 的型別名稱是 "
            "lateterm.geography。請先執行：ALTER EXTENSION postgis SET SCHEMA lateterm;"
        )

    bind.exec_driver_sql(SQL_FILE.read_text(encoding="utf-8"))


def downgrade() -> None:
    # baseline 不對既有資料庫反向刪表；空資料庫要重置請直接重建。
    pass
