"""Alembic 環境設定：管理本專案用到的全部 PostgreSQL schema。

涵蓋範圍：

- `wow`：本專案自有資料，由 `backend/models/` 的模型對應，可用 autogenerate。
- `lateterm`、`app`、`rentdezhun`：外部（爬蟲／ML 批次）建立的來源資料。
  結構以 `alembic/baseline/*.sql`（由 PROD `pg_dump` 產生）固定下來，
  **之後的變更一律手寫 migration**：模型只是唯讀對應且不完整，開放
  autogenerate 會產生大量假的 drop。

版本表只有一個：`wow.alembic_version`（`version_table_schema="wow"`）。
爬蟲專案原本的 `lateterm.alembic_version` 已由 `20261105_03` 移除。

連線字串取自 `backend.config.settings`（會讀取 `.env` 與 `DATABASE_URL`）。
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool, text

import backend.models  # noqa: F401 - 匯入以註冊全部模型（autogenerate 需要）
from backend.config.settings import settings
from backend.persistence.db.base import Base

config = context.config

# 連線字串以應用程式設定為準；`%` 需轉義，避免 ConfigParser 插值。
config.set_main_option("sqlalchemy.url", settings.database_url.replace("%", "%%"))

if config.config_file_name is not None:
    # 設定檔包含中文，明確使用 UTF-8，避免 Windows 使用 CP950。
    fileConfig(config.config_file_name, encoding="utf-8")

# autogenerate 的比對基準：`backend/models/` 的全部模型（結構見
# docs/db/wow-site-db.md）。
target_metadata = Base.metadata

# 網站正式資料所在的 schema，也是版本表的位置。
SCHEMA = "wow"


def include_name(name, type_, parent_names):
    """autogenerate 只比對 `wow` schema。

    連線內含 `lateterm`／`app`／`rentdezhun`：這些來源 schema 已納入版控
    （`20260929_01`～`03` 的 baseline），但結構只用手寫 migration 維護，
    不交給 autogenerate——它們由外部流程整表覆蓋，模型也不完整。
    不加此過濾會讓 autogenerate 產生大量 drop 其他 schema 的假差異。
    """
    if type_ == "schema":
        return name == SCHEMA
    return True


def include_object(obj, name, type_, reflected, compare_to):
    """模型側也只比對 `wow`。

    `lateterm`／`app`／`rentdezhun` 的模型是「來源資料的唯讀對應」，由同步
    腳本整表覆蓋，不歸 autogenerate 管；`include_name` 只過濾了資料庫那一側，
    少了這個過濾器 autogenerate 會把這些模型當成「資料庫缺表」而產生
    CREATE TABLE。
    """
    if type_ == "table":
        return obj.schema in (None, SCHEMA)
    return True


def run_migrations_offline() -> None:
    """離線模式：不連線，只輸出 SQL（`alembic upgrade head --sql`）。"""
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        include_schemas=True,
        include_name=include_name,
        include_object=include_object,
        version_table_schema=SCHEMA,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """連線模式：建立 Engine 並在交易中套用 migration。"""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        # 版本表位於 `wow` schema；Alembic 會「先建立版本表、才執行 migration」，
        # 因此全新資料庫必須先確保該 schema 存在（僅 PostgreSQL）。
        #
        # PostGIS 的 `geography` 型別與 `ST_*` 函式在本專案資料庫安裝於 `lateterm`
        # schema，不在預設 search_path 內。這裡一併查出 extension 所在 schema 並加進
        # 連線的 search_path，migration 即可直接使用 `geography(Point, 4326)`，
        # 不必把 schema 名稱硬編碼進 migration。
        if connection.dialect.name == "postgresql":
            connection.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{SCHEMA}"'))

            extension_schema = connection.execute(
                text(
                    "SELECT n.nspname FROM pg_extension e "
                    "JOIN pg_namespace n ON n.oid = e.extnamespace "
                    "WHERE e.extname = 'postgis'"
                )
            ).scalar()

            search_path = [SCHEMA, "public"]
            if extension_schema:
                search_path.append(extension_schema)
            connection.execute(
                text("SET search_path TO " + ", ".join(f'"{p}"' for p in search_path))
            )
            connection.commit()

        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_schemas=True,
            include_name=include_name,
            include_object=include_object,
            version_table_schema=SCHEMA,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
