"""房東居住環境結果；不混用 591 listing_id。"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261102_09"
down_revision = "20261102_08"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("landlord_listing", sa.Column("environment_analysis", postgresql.JSONB(), nullable=True), schema="wow")


def downgrade():
    op.drop_column("landlord_listing", "environment_analysis", schema="wow")
