"""create admin tables

Revision ID: 20261102_01
Revises: 20261101_01
Create Date: 2026-11-02 10:00:00.000000

管理後台的三張表：管理員帳號、登入紀錄、稽核紀錄。與會員（`wow.users`、
`wow.sessions`）完全分開，避免一般會員帳號被誤設為管理員，也讓 session 效期
與稽核規則可以各自調整。
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "20261102_01"
down_revision: Union[str, Sequence[str], None] = "20261101_01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """新增管理員帳號、登入紀錄與稽核紀錄。"""

    # 1. 管理員帳號。角色先建好三種；權限對照在
    #    backend/security/admin_permissions.py，不以資料表管理。
    op.create_table(
        "admin_users",
        sa.Column(
            "admin_id",
            sa.BigInteger(),
            sa.Identity(always=True),
            primary_key=True,
        ),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("display_name", sa.String(50), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column(
            "password_algo",
            sa.String(20),
            nullable=False,
            server_default=sa.text("'argon2id'"),
        ),
        sa.Column("role", sa.String(20), nullable=False),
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
        sa.Column("last_login_at", sa.DateTime(timezone=True)),
        sa.Column(
            "password_changed_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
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
        # 新增角色時記得同步改這裡與 admin_permissions.py（需另寫 migration）。
        sa.CheckConstraint(
            "role IN ('super_admin', 'operator', 'reviewer')",
            name="ck_admin_users_role",
        ),
        # A：正常；I：停用；L：暫時鎖定（連續登入失敗）。
        sa.CheckConstraint(
            "status IN ('A', 'I', 'L')",
            name="ck_admin_users_status",
        ),
        sa.CheckConstraint(
            "failed_attempts >= 0",
            name="ck_admin_users_failed_attempts",
        ),
        schema="wow",
    )

    # Email 不分大小寫唯一，避免建立只有大小寫不同的重複帳號。
    op.create_index(
        "admin_users_email_lower_idx",
        "admin_users",
        [sa.text("lower(email)")],
        unique=True,
        schema="wow",
    )

    # 2. 管理員登入紀錄。資料庫只保存 token 雜湊。
    op.create_table(
        "admin_sessions",
        sa.Column("session_id", sa.Uuid(), primary_key=True),
        sa.Column(
            "admin_id",
            sa.BigInteger(),
            sa.ForeignKey("wow.admin_users.admin_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(64), nullable=False),
        # IPv4／IPv6 都以字串保存：本機開發、反向代理與測試都不需要 inet 型別。
        sa.Column("ip", sa.String(45)),
        sa.Column("user_agent", sa.Text()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        # 閒置逾時用；每個請求最多每五分鐘更新一次。
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        schema="wow",
    )

    op.create_index(
        "admin_sessions_admin_id_idx",
        "admin_sessions",
        ["admin_id"],
        schema="wow",
    )
    op.create_index(
        "admin_sessions_token_hash_idx",
        "admin_sessions",
        ["token_hash"],
        unique=True,
        schema="wow",
    )

    # 3. 稽核紀錄：登入、登出、帳號維護與之後的審核操作都寫在這裡。
    op.create_table(
        "admin_audit_log",
        sa.Column(
            "audit_id",
            sa.BigInteger(),
            sa.Identity(always=True),
            primary_key=True,
        ),
        sa.Column(
            "admin_id",
            sa.BigInteger(),
            sa.ForeignKey("wow.admin_users.admin_id", ondelete="SET NULL"),
        ),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("target_type", sa.String(32)),
        sa.Column("target_id", sa.String(64)),
        # 不放密碼、token 或完整 cookie；只放判斷問題所需的欄位。
        sa.Column(
            "detail",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("ip", sa.String(45)),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        schema="wow",
    )

    op.create_index(
        "admin_audit_log_created_at_idx",
        "admin_audit_log",
        [sa.text("created_at DESC")],
        schema="wow",
    )
    op.create_index(
        "admin_audit_log_admin_id_idx",
        "admin_audit_log",
        ["admin_id", sa.text("created_at DESC")],
        schema="wow",
    )


def downgrade() -> None:
    op.drop_table("admin_audit_log", schema="wow")
    op.drop_table("admin_sessions", schema="wow")
    op.drop_table("admin_users", schema="wow")
