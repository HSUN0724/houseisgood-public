"""移除舊的 `lateterm.alembic_version`。

爬蟲專案原本在 `lateterm` 自己維護版本表（最後一筆是 `dcc237d590cd`，對應的
migration 檔已經不在任何地方）。納入本專案後，版本的唯一來源是
`wow.alembic_version`；留著舊表只會讓人誤以為有兩套版本鏈。

`scripts/sync_source_data.py` 原本會同步這張表，已一併移除。
"""

import sqlalchemy as sa
from alembic import op

revision = "20261105_03"
down_revision = "20261105_02"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DROP TABLE IF EXISTS lateterm.alembic_version")


def downgrade() -> None:
    # 還原結構（不含舊版本號 `dcc237d590cd`）：那個版本號已無法重現，
    # 寫回去只會讓版本判斷出錯。
    bind = op.get_bind()
    exists = bind.execute(
        sa.text("SELECT to_regclass('lateterm.alembic_version') IS NOT NULL")
    ).scalar()
    if exists:
        return
    op.execute(
        "CREATE TABLE lateterm.alembic_version ("
        "version_num character varying(32) NOT NULL, "
        "CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num))"
    )
