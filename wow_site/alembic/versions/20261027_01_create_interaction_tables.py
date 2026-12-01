"""create interaction tables

Revision ID: 20261027_01
Revises: 20261021_02
Create Date: 2026-10-27 19:45:00.000000

收藏與 AI 助手對話。房源在 `lateterm`／`wow.house`，這裡只存 `listing_id`，
刻意不建立跨 schema 外鍵——來源資料會由同步腳本整表重建。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '20261027_01'
down_revision: Union[str, Sequence[str], None] = '20261021_02'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. 收藏：主鍵 (user_id, listing_id) 讓重複收藏自然去重。
    op.create_table(
        "favorite",
        sa.Column(
            "user_id",
            sa.BigInteger(),
            sa.ForeignKey("wow.users.user_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("listing_id", sa.BigInteger(), primary_key=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        schema="wow",
    )
    op.create_index(
        "ix_favorite_user_created",
        "favorite",
        ["user_id", "created_at"],
        schema="wow",
    )

    # 2. 對話：刪除會員時一併刪除。
    op.create_table(
        "conversation",
        sa.Column("id", sa.Integer(), sa.Identity(always=False), primary_key=True),
        sa.Column(
            "user_id",
            sa.BigInteger(),
            sa.ForeignKey("wow.users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(80), nullable=False),
        sa.Column(
            "context_ids",
            postgresql.ARRAY(sa.BigInteger()),
            nullable=False,
            server_default=sa.text("'{}'::bigint[]"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        schema="wow",
    )
    op.create_index(
        "ix_conversation_user_updated",
        "conversation",
        ["user_id", "updated_at"],
        schema="wow",
    )

    # 3. 訊息：助手回傳的房源卡片存在 payload。
    op.create_table(
        "conversation_message",
        sa.Column("id", sa.Integer(), sa.Identity(always=False), primary_key=True),
        sa.Column(
            "conversation_id",
            sa.Integer(),
            sa.ForeignKey("wow.conversation.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("payload", postgresql.JSONB()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        schema="wow",
    )
    op.create_index(
        "ix_conversation_message_conversation_id",
        "conversation_message",
        ["conversation_id"],
        schema="wow",
    )


def downgrade() -> None:
    op.drop_table("conversation_message", schema="wow")
    op.drop_table("conversation", schema="wow")
    op.drop_table("favorite", schema="wow")
