"""會員房東刊登資料；本階段僅提供 migration，不自動執行。"""

from alembic import op
import sqlalchemy as sa

revision = "20261031_03"
down_revision = "20261031_02"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "landlord_listing",
        sa.Column("house_id", sa.BigInteger(), sa.ForeignKey("wow.house.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("owner_user_id", sa.BigInteger(), sa.ForeignKey("wow.users.user_id"), nullable=False),
        sa.Column("request_key", sa.Uuid(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="unpublished"),
        sa.Column("analysis_status", sa.Text(), nullable=False, server_default="pending"),
        sa.Column("deposit", sa.Integer(), nullable=False),
        sa.Column("management_fee", sa.Integer(), nullable=False),
        sa.Column("rental_subsidy", sa.Boolean(), nullable=False),
        sa.Column("additional_notes", sa.Text(), nullable=False),
        sa.Column("contact_name", sa.Text(), nullable=False),
        sa.Column("contact_phone", sa.Text(), nullable=False),
        sa.Column("contact_role", sa.Text(), nullable=False),
        sa.Column("contact_hours", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("owner_user_id", "request_key", name="uq_landlord_request"),
        sa.CheckConstraint("status IN ('unpublished', 'published', 'withdrawn')", name="ck_landlord_status"),
        sa.CheckConstraint("analysis_status IN ('pending', 'done', 'failed')", name="ck_landlord_analysis_status"),
        sa.CheckConstraint("contact_role IN ('landlord', 'agent')", name="ck_landlord_contact_role"),
        sa.CheckConstraint("deposit >= 0 AND management_fee >= 0", name="ck_landlord_fees"),
        schema="wow",
    )
    op.create_index("ix_landlord_owner_updated", "landlord_listing", ["owner_user_id", "updated_at"], schema="wow")


def downgrade():
    op.drop_table("landlord_listing", schema="wow")
