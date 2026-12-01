"""任務主鍵改成整數流水號：`job_key` text → integer。

舊的 key 是 `scripts.demo_job` 這種字串，改成整數時必須先建立對照表
（包含只存在於歷史紀錄、定義已刪除的 key），再逐表換欄位與約束。
新任務由 `wow.admin_job_definition_key_seq` 配發號碼。

**downgrade 是有損的**：舊的可讀名稱無法還原，只會變成 `'1'`、`'2'`。
"""

import sqlalchemy as sa
from alembic import op

revision = "20261103_07"
down_revision = "20261103_06"
branch_labels = None
depends_on = None

SEQUENCE = "admin_job_definition_key_seq"


def upgrade() -> None:
    # 1. 舊 key → 新整數（排序固定，重跑結果一致）。
    op.execute(
        """
        CREATE TEMP TABLE job_key_map AS
        WITH all_keys AS (
            SELECT job_key FROM wow.admin_job_definition
            UNION SELECT job_key FROM wow.admin_job
            UNION SELECT job_key FROM wow.admin_job_schedule
            UNION SELECT job_key FROM wow.admin_job_notification
            UNION SELECT from_key FROM wow.admin_job_edge
            UNION SELECT to_key FROM wow.admin_job_edge
        )
        SELECT job_key AS old_key,
               row_number() OVER (ORDER BY job_key)::integer AS new_key
          FROM all_keys
        """
    )

    # 2. 拆掉依賴舊型別的約束與索引。
    op.execute(
        "ALTER TABLE wow.admin_job_notification"
        " DROP CONSTRAINT admin_job_notification_job_key_fkey"
    )
    for name in ("fk_admin_job_edge_from", "fk_admin_job_edge_to"):
        op.execute(f"ALTER TABLE wow.admin_job_edge DROP CONSTRAINT {name}")
    for name in ("pk_admin_job_edge", "uq_admin_job_edge_to", "ck_admin_job_edge_not_self"):
        op.execute(f"ALTER TABLE wow.admin_job_edge DROP CONSTRAINT {name}")
    op.execute("DROP INDEX wow.admin_job_active_key_idx")
    op.execute("ALTER TABLE wow.admin_job_schedule DROP CONSTRAINT admin_job_schedule_pkey")
    op.execute("ALTER TABLE wow.admin_job_notification DROP CONSTRAINT pk_admin_job_notification")
    op.execute("ALTER TABLE wow.admin_job_definition DROP CONSTRAINT admin_job_definition_pkey")

    # 3. 換欄位。
    _convert("wow.admin_job_definition", [("job_key", "job_key_new")])
    op.execute(
        "ALTER TABLE wow.admin_job_definition"
        " ADD CONSTRAINT admin_job_definition_pkey PRIMARY KEY (job_key)"
    )

    _convert("wow.admin_job", [("job_key", "job_key_new")])
    op.execute(
        "CREATE UNIQUE INDEX admin_job_active_key_idx ON wow.admin_job (job_key)"
        " WHERE status IN ('pending', 'running')"
    )

    _convert("wow.admin_job_schedule", [("job_key", "job_key_new")])
    op.execute(
        "ALTER TABLE wow.admin_job_schedule"
        " ADD CONSTRAINT admin_job_schedule_pkey PRIMARY KEY (job_key)"
    )

    _convert("wow.admin_job_notification", [("job_key", "job_key_new")])
    op.execute(
        "ALTER TABLE wow.admin_job_notification"
        " ADD CONSTRAINT pk_admin_job_notification PRIMARY KEY (job_key, email)"
    )
    op.execute(
        "ALTER TABLE wow.admin_job_notification"
        " ADD CONSTRAINT admin_job_notification_job_key_fkey"
        " FOREIGN KEY (job_key) REFERENCES wow.admin_job_definition(job_key)"
        " ON DELETE CASCADE"
    )

    _convert(
        "wow.admin_job_edge",
        [("from_key", "from_key_new"), ("to_key", "to_key_new")],
    )
    op.execute(
        "ALTER TABLE wow.admin_job_edge"
        " ADD CONSTRAINT pk_admin_job_edge PRIMARY KEY (from_key, to_key)"
    )
    op.execute(
        "ALTER TABLE wow.admin_job_edge"
        " ADD CONSTRAINT ck_admin_job_edge_not_self CHECK (from_key <> to_key)"
    )
    op.execute(
        "ALTER TABLE wow.admin_job_edge"
        " ADD CONSTRAINT uq_admin_job_edge_to UNIQUE (to_key)"
    )
    for column, name in (("from_key", "fk_admin_job_edge_from"), ("to_key", "fk_admin_job_edge_to")):
        op.execute(
            f"ALTER TABLE wow.admin_job_edge ADD CONSTRAINT {name}"
            f" FOREIGN KEY ({column}) REFERENCES wow.admin_job_definition(job_key)"
            " ON DELETE CASCADE"
        )

    # 4. 新任務由序列配發。
    op.execute(f"CREATE SEQUENCE wow.{SEQUENCE}")
    op.execute(
        f"SELECT setval('wow.{SEQUENCE}',"
        " COALESCE((SELECT max(job_key) FROM wow.admin_job_definition), 0), true)"
    )
    op.execute(
        "ALTER TABLE wow.admin_job_definition ALTER COLUMN job_key"
        f" SET DEFAULT nextval('wow.{SEQUENCE}')"
    )
    op.execute(
        f"ALTER SEQUENCE wow.{SEQUENCE}"
        " OWNED BY wow.admin_job_definition.job_key"
    )
    op.execute("DROP TABLE job_key_map")


def _convert(table: str, columns: list[tuple[str, str]]) -> None:
    for old, new in columns:
        op.execute(f"ALTER TABLE {table} ADD COLUMN {new} integer")
        op.execute(
            f"UPDATE {table} t SET {new} = m.new_key"
            f" FROM job_key_map m WHERE t.{old} = m.old_key"
        )
    for old, new in columns:
        op.execute(f"ALTER TABLE {table} DROP COLUMN {old}")
        op.execute(f"ALTER TABLE {table} RENAME COLUMN {new} TO {old}")
        op.execute(f"ALTER TABLE {table} ALTER COLUMN {old} SET NOT NULL")


def downgrade() -> None:
    # 有損：只還原成數字字串。
    op.execute(
        "ALTER TABLE wow.admin_job_definition ALTER COLUMN job_key DROP DEFAULT"
    )
    op.execute(f"DROP SEQUENCE wow.{SEQUENCE}")

    op.execute(
        "ALTER TABLE wow.admin_job_notification"
        " DROP CONSTRAINT admin_job_notification_job_key_fkey"
    )
    for name in ("fk_admin_job_edge_from", "fk_admin_job_edge_to"):
        op.execute(f"ALTER TABLE wow.admin_job_edge DROP CONSTRAINT {name}")
    for name in ("pk_admin_job_edge", "uq_admin_job_edge_to", "ck_admin_job_edge_not_self"):
        op.execute(f"ALTER TABLE wow.admin_job_edge DROP CONSTRAINT {name}")
    op.execute("DROP INDEX wow.admin_job_active_key_idx")
    op.execute("ALTER TABLE wow.admin_job_schedule DROP CONSTRAINT admin_job_schedule_pkey")
    op.execute("ALTER TABLE wow.admin_job_notification DROP CONSTRAINT pk_admin_job_notification")
    op.execute("ALTER TABLE wow.admin_job_definition DROP CONSTRAINT admin_job_definition_pkey")

    _convert_back("wow.admin_job_definition", [("job_key", "job_key_new")])
    op.execute(
        "ALTER TABLE wow.admin_job_definition"
        " ADD CONSTRAINT admin_job_definition_pkey PRIMARY KEY (job_key)"
    )

    _convert_back("wow.admin_job", [("job_key", "job_key_new")])
    op.execute(
        "CREATE UNIQUE INDEX admin_job_active_key_idx ON wow.admin_job (job_key)"
        " WHERE status IN ('pending', 'running')"
    )

    _convert_back("wow.admin_job_schedule", [("job_key", "job_key_new")])
    op.execute(
        "ALTER TABLE wow.admin_job_schedule"
        " ADD CONSTRAINT admin_job_schedule_pkey PRIMARY KEY (job_key)"
    )

    _convert_back("wow.admin_job_notification", [("job_key", "job_key_new")])
    op.execute(
        "ALTER TABLE wow.admin_job_notification"
        " ADD CONSTRAINT pk_admin_job_notification PRIMARY KEY (job_key, email)"
    )
    op.execute(
        "ALTER TABLE wow.admin_job_notification"
        " ADD CONSTRAINT admin_job_notification_job_key_fkey"
        " FOREIGN KEY (job_key) REFERENCES wow.admin_job_definition(job_key)"
        " ON DELETE CASCADE"
    )

    _convert_back(
        "wow.admin_job_edge",
        [("from_key", "from_key_new"), ("to_key", "to_key_new")],
    )
    op.execute(
        "ALTER TABLE wow.admin_job_edge"
        " ADD CONSTRAINT pk_admin_job_edge PRIMARY KEY (from_key, to_key)"
    )
    op.execute(
        "ALTER TABLE wow.admin_job_edge"
        " ADD CONSTRAINT ck_admin_job_edge_not_self CHECK (from_key <> to_key)"
    )
    op.execute(
        "ALTER TABLE wow.admin_job_edge"
        " ADD CONSTRAINT uq_admin_job_edge_to UNIQUE (to_key)"
    )
    for column, name in (("from_key", "fk_admin_job_edge_from"), ("to_key", "fk_admin_job_edge_to")):
        op.execute(
            f"ALTER TABLE wow.admin_job_edge ADD CONSTRAINT {name}"
            f" FOREIGN KEY ({column}) REFERENCES wow.admin_job_definition(job_key)"
            " ON DELETE CASCADE"
        )


def _convert_back(table: str, columns: list[tuple[str, str]]) -> None:
    for old, new in columns:
        op.execute(f"ALTER TABLE {table} ADD COLUMN {new} text")
        op.execute(f"UPDATE {table} SET {new} = {old}::text")
    for old, new in columns:
        op.execute(f"ALTER TABLE {table} DROP COLUMN {old}")
        op.execute(f"ALTER TABLE {table} RENAME COLUMN {new} TO {old}")
        op.execute(f"ALTER TABLE {table} ALTER COLUMN {old} SET NOT NULL")
