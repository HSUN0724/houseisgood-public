"""任務接續執行：admin_job_edge，以及執行紀錄的觸發來源與深度。

`admin_job_edge` 是一條有向邊（A 完成 → 排入 B），條件為
success／failure／always。`admin_job.triggered_by_job_id` 讓歷史紀錄
看得出「B 是被哪一筆 A 觸發的」。
"""

import sqlalchemy as sa
from alembic import op

revision = "20261103_05"
down_revision = "20261103_04"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "admin_job_edge",
        sa.Column("from_key", sa.Text(), nullable=False),
        sa.Column("to_key", sa.Text(), nullable=False),
        sa.Column(
            "condition",
            sa.String(16),
            nullable=False,
            server_default=sa.text("'success'"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("from_key <> to_key", name="ck_admin_job_edge_not_self"),
        sa.CheckConstraint(
            "condition IN ('success', 'failure', 'always')",
            name="ck_admin_job_edge_condition",
        ),
        sa.ForeignKeyConstraint(
            ["from_key"],
            ["wow.admin_job_definition.job_key"],
            name="fk_admin_job_edge_from",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["to_key"],
            ["wow.admin_job_definition.job_key"],
            name="fk_admin_job_edge_to",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("from_key", "to_key", name="pk_admin_job_edge"),
        schema="wow",
    )

    op.add_column(
        "admin_job",
        sa.Column("triggered_by_job_id", sa.BigInteger(), nullable=True),
        schema="wow",
    )
    op.add_column(
        "admin_job",
        sa.Column(
            "chain_depth", sa.Integer(), nullable=False, server_default=sa.text("0")
        ),
        schema="wow",
    )
    op.create_foreign_key(
        "fk_admin_job_triggered_by",
        "admin_job",
        "admin_job",
        ["triggered_by_job_id"],
        ["job_id"],
        source_schema="wow",
        referent_schema="wow",
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_admin_job_triggered_by", "admin_job", type_="foreignkey", schema="wow"
    )
    op.drop_column("admin_job", "chain_depth", schema="wow")
    op.drop_column("admin_job", "triggered_by_job_id", schema="wow")
    op.drop_table("admin_job_edge", schema="wow")
