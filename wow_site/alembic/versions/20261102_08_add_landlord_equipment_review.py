"""房東設備確認；新增欄位，不改寫原始刊登或辨識資料。"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261102_08"
down_revision = "20261101_02"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("landlord_listing", sa.Column("analysis_run_id", sa.Text(), nullable=True), schema="wow")
    op.add_column("landlord_listing", sa.Column("confirmed_facilities", postgresql.JSONB(), nullable=True), schema="wow")
    op.add_column("landlord_listing", sa.Column("confirmation_snapshot", sa.Text(), nullable=True), schema="wow")
    op.create_foreign_key("fk_landlord_analysis_run", "landlord_listing", "detection_run",
                          ["analysis_run_id"], ["run_id"], source_schema="wow", referent_schema="wow", ondelete="SET NULL")


def downgrade():
    op.drop_constraint("fk_landlord_analysis_run", "landlord_listing", schema="wow", type_="foreignkey")
    op.drop_column("landlord_listing", "confirmation_snapshot", schema="wow")
    op.drop_column("landlord_listing", "confirmed_facilities", schema="wow")
    op.drop_column("landlord_listing", "analysis_run_id", schema="wow")
