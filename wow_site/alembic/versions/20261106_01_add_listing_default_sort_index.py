"""加速預設排序的搜尋（`search()` 的無偏好路徑）。

`ListingRepository.page_candidate_keys()` 的排序鍵是
`(rent, upload_date DESC NULLS LAST, id)`，但 `lateterm.listing` 只有主鍵，
所以每次搜尋都要 Seq Scan 4 萬列再 top-N 排序（實測 85–105 ms）。

這個索引把排序鍵直接排好，並用 `INCLUDE` 帶上 join 需要的
`fk_source_listing_id`；少了 `INCLUDE`，planner 仍要回 heap 取欄位，
索引就不會被選用（實測過沒有效）。

- 大小約 1.6 MB、build 40 ms。
- 只影響讀取；同步流程是 TRUNCATE + 重灌，索引會留著。
- `rent` 的範圍條件（3,000–500,000）幾乎所有列都符合，不需要 partial。
"""

from alembic import op

revision = "20261106_01"
down_revision = "20261105_05"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 建索引期間不鎖寫入。CONCURRENTLY 不能在交易內執行，走 autocommit block。
    with op.get_context().autocommit_block():
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_listing_default_sort "
            "ON lateterm.listing (rent, upload_date DESC NULLS LAST, id) "
            "INCLUDE (fk_source_listing_id)"
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS lateterm.ix_listing_default_sort")
