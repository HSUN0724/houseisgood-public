"""每個任務最多一個前置任務：`admin_job_edge.to_key` 唯一。

關係改成在「被觸發的任務」身上設定：B 宣告「當前一個任務 A 完成且符合
條件時執行我」。A 仍可以觸發多個後續（fan-out），但 B 只能有一個來源。
"""

from alembic import op

revision = "20261103_06"
down_revision = "20261103_05"
branch_labels = None
depends_on = None

CONSTRAINT = "uq_admin_job_edge_to"


def upgrade() -> None:
    # 既有的重複來源只留一個（from_key 最小的），避免建約束時失敗。
    op.execute(
        """
        DELETE FROM wow.admin_job_edge a
              USING wow.admin_job_edge b
              WHERE a.to_key = b.to_key
                AND a.from_key > b.from_key
        """
    )
    op.create_unique_constraint(CONSTRAINT, "admin_job_edge", ["to_key"], schema="wow")


def downgrade() -> None:
    op.drop_constraint(
        CONSTRAINT, "admin_job_edge", type_="unique", schema="wow"
    )
