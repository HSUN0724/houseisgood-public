"""以 trigram 索引加速 `wow.place` 的關鍵字比對。

`PlaceRepository.matching()` / `matching_in_district()` 使用
`ILIKE '%關鍵字%'`，前後都有萬用字元，B-tree 無法使用，只能整表掃描
（95,537 列約 110 ms）。`pg_trgm` 的 GIN 索引可支援任意位置子字串。

注意：trigram 需要三個字元以上；`大安`、`信義`、`捷運` 這類兩字關鍵字
不會用到索引，仍走 Seq Scan（實測約 110 ms，屬已知限制）。
"""

from alembic import op

revision = "20261105_01"
down_revision = "20261104_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # pg_trgm 是 trusted extension（PostgreSQL 13+），DB owner 可自行安裝。
    #
    # 裝在 `wow`：本庫的 public schema 是空的（DEV 甚至沒有），PostGIS 也裝在
    # lateterm，讓網站相依的擴充全部落在自己管的 schema 內最好追蹤。
    # `wow` 由 alembic env.py 在跑 migration 前建立，這裡必然存在。
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm SCHEMA wow")

    # 建索引期間不鎖寫入。CONCURRENTLY 不能在交易內執行，走 autocommit block。
    with op.get_context().autocommit_block():
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_place_search_text_trgm "
            "ON wow.place USING gin (search_text gin_trgm_ops)"
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS wow.ix_place_search_text_trgm")
    # 刻意保留 pg_trgm：其他查詢或索引可能已在使用，移除 extension 風險較高。
