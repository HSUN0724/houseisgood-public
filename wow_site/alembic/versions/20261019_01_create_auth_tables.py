"""create auth tables

Revision ID: 20261019_01
Revises: 20261018_01
Create Date: 2026-10-19 22:00:12.809115

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '20261019_01'
down_revision: Union[str, Sequence[str], None] = '20261018_01'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """只在既有 wow schema 新增四張會員資料表。"""

    # 1. 會員帳號：其他會員資料表會透過外鍵參照它。
    op.create_table(
        "users",
        sa.Column(
            "user_id",
            sa.BigInteger(),
            sa.Identity(always=True),
            primary_key=True,
        ),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("user_name", sa.String(30), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column(
            "password_algo",
            sa.String(20),
            nullable=False,
            server_default=sa.text("'argon2id'"),
        ),
        sa.Column(
            "status",
            sa.String(1),
            nullable=False,
            server_default=sa.text("'A'"),
        ),
        sa.Column(
            "failed_attempts",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("locked_until", sa.DateTime(timezone=True)),
        sa.Column("email_verified_at", sa.DateTime(timezone=True)),
        sa.Column(
            "password_changed_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("last_login_at", sa.DateTime(timezone=True)),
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
        sa.CheckConstraint(
            "status IN ('A', 'I', 'L')",
            name="ck_users_status",
        ),
        sa.CheckConstraint(
            "failed_attempts >= 0",
            name="ck_users_failed_attempts",
        ),
        schema="wow",
    )

    # Email 不分大小寫唯一。
    op.create_index(
        "users_email_lower_idx",
        "users",
        [sa.text("lower(email)")],
        unique=True,
        schema="wow",
    )

    # 2. 註冊 Email 驗證，尚未建立會員時也能保存。
    op.create_table(
        "email_verifications",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("code_hash", sa.String(64), nullable=False),
        sa.Column("flow_token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("failed_attempts", sa.Integer(), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True)),
        sa.Column("consumed_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("email"),
        schema="wow",
    )

    # 3. 登入紀錄：刪除會員時，一併刪除其登入紀錄。
    op.create_table(
        "sessions",
        sa.Column("session_id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id",
            sa.BigInteger(),
            sa.ForeignKey("wow.users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("user_agent", sa.Text()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        schema="wow",
    )

    op.create_index(
        "sessions_user_id_idx",
        "sessions",
        ["user_id"],
        schema="wow",
    )
    op.create_index(
        "sessions_token_hash_idx",
        "sessions",
        ["token_hash"],
        unique=True,
        schema="wow",
    )

    # 4. 一次性重設密碼憑證。
    op.create_table(
        "password_reset_tokens",
        sa.Column("token_id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id",
            sa.BigInteger(),
            sa.ForeignKey("wow.users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        schema="wow",
    )

    op.create_index(
        "prt_user_id_idx",
        "password_reset_tokens",
        ["user_id"],
        schema="wow",
    )
    op.create_index(
        "prt_token_hash_idx",
        "password_reset_tokens",
        ["token_hash"],
        unique=True,
        schema="wow",
    )


def downgrade() -> None:
    """
    移除本次新增的會員表，不移除 wow schema 或房源表。

    注意：執行 downgrade 會刪除這四張表內的資料。
    """

    # 先刪除參照 users 的表，最後才刪除 users。
    # 資料表移除時，其索引也會一併移除。
    op.drop_table("password_reset_tokens", schema="wow")
    op.drop_table("sessions", schema="wow")
    op.drop_table("email_verifications", schema="wow")
    op.drop_table("users", schema="wow")
