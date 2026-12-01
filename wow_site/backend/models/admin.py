"""管理後台的資料庫模型。

三張表與會員系統完全分開（見 `alembic/versions/20261102_01_create_admin_tables.py`）：

* :class:`AdminUser` —— 管理員帳號與角色。
* :class:`AdminSession` —— 登入紀錄；資料庫只保存 token 的雜湊。
* :class:`AdminAuditLog` —— 誰在什麼時候做了什麼；不放密碼或 token。

角色與權限的對照不看資料庫，定義在 `backend/security/admin_permissions.py`。
"""

from __future__ import annotations

import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.persistence.db.base import Base


class AdminUser(Base):
    """管理員帳號，對應 `wow.admin_users`。"""

    __tablename__ = "admin_users"

    __table_args__ = (
        CheckConstraint(
            "role IN ('super_admin', 'operator', 'reviewer')",
            name="ck_admin_users_role",
        ),
        CheckConstraint(
            "status IN ('A', 'I', 'L')",
            name="ck_admin_users_status",
        ),
        CheckConstraint(
            "failed_attempts >= 0",
            name="ck_admin_users_failed_attempts",
        ),
        Index(
            "admin_users_email_lower_idx",
            func.lower(text("email")),
            unique=True,
        ),
    )

    admin_id: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )

    email: Mapped[str] = mapped_column(String(254), nullable=False)
    display_name: Mapped[str] = mapped_column(String(50), nullable=False)

    # 只保存 Argon2id 雜湊，不保存原始密碼。
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    password_algo: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'argon2id'")
    )

    # super_admin / operator / reviewer，權限對照見 admin_permissions.py。
    role: Mapped[str] = mapped_column(String(20), nullable=False)

    # A：正常；I：停用；L：連續登入失敗暫時鎖定。
    status: Mapped[str] = mapped_column(
        String(1), nullable=False, server_default=text("'A'")
    )
    failed_attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    locked_until: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True)
    )

    last_login_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    password_changed_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # 新帳號、被重設或被強制變更時為 True；登入後只能改密碼。
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    # 到期後（與 must_change_password 同一條路徑）只能改密碼。
    password_expires_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class AdminSession(Base):
    """管理員登入紀錄，對應 `wow.admin_sessions`。"""

    __tablename__ = "admin_sessions"

    __table_args__ = (
        Index("admin_sessions_admin_id_idx", "admin_id"),
        Index("admin_sessions_token_hash_idx", "token_hash", unique=True),
    )

    session_id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid4
    )

    admin_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("wow.admin_users.admin_id", ondelete="CASCADE"),
        nullable=False,
    )

    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    ip: Mapped[str | None] = mapped_column(String(45))
    user_agent: Mapped[str | None] = mapped_column(Text)

    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # 閒置逾時判斷用；不是每個請求都寫入（見 admin_auth_service）。
    last_seen_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    revoked_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True)
    )


class AdminAuditLog(Base):
    """管理後台稽核紀錄，對應 `wow.admin_audit_log`。"""

    __tablename__ = "admin_audit_log"

    __table_args__ = (
        Index("admin_audit_log_created_at_idx", text("created_at DESC")),
        Index("admin_audit_log_admin_id_idx", "admin_id", text("created_at DESC")),
    )

    audit_id: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )

    # 帳號被刪除時保留紀錄，只把關聯設為 NULL。
    admin_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("wow.admin_users.admin_id", ondelete="SET NULL"),
    )

    # 例：admin.login.success、admin.login.failure、admin.account.role_change。
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    target_type: Mapped[str | None] = mapped_column(String(32))
    target_id: Mapped[str | None] = mapped_column(String(64))

    # 只放判斷問題所需的欄位；不得包含密碼、token 或完整 cookie。
    detail: Mapped[dict] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    ip: Mapped[str | None] = mapped_column(String(45))

    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
