"""管理後台的資料存取，對應 `wow.admin_users`、`wow.admin_sessions`、
`wow.admin_audit_log`。

不負責密碼核對、鎖定規則或角色權限；那些在 service 與
`backend/security/admin_permissions.py`。
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from backend.models.admin import AdminAuditLog, AdminSession, AdminUser


class AdminUserRepository:
    """操作 `wow.admin_users`。"""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_email(
        self,
        email: str,
        *,
        for_update: bool = False,
    ) -> AdminUser | None:
        """不分大小寫查詢 Email；需要時鎖定資料列。"""

        stmt = select(AdminUser).where(
            func.lower(AdminUser.email) == email.lower()
        )
        if for_update:
            # 同一帳號的登入請求依序更新失敗次數。
            stmt = stmt.with_for_update()
        return self.session.scalar(stmt)

    def get_by_id(
        self,
        admin_id: int,
        *,
        for_update: bool = False,
    ) -> AdminUser | None:
        """依編號查詢；需要時鎖定資料列。"""

        stmt = select(AdminUser).where(AdminUser.admin_id == admin_id)
        if for_update:
            stmt = stmt.with_for_update()
        return self.session.scalar(stmt)

    def list_all(self) -> list[AdminUser]:
        """列出所有管理員，最近登入的排前面。"""

        stmt = select(AdminUser).order_by(
            AdminUser.last_login_at.desc().nullslast(),
            AdminUser.admin_id,
        )
        return list(self.session.scalars(stmt))

    def lock_active_super_admins(self) -> list[AdminUser]:
        """鎖定所有啟用中的 super_admin。

        只在使用者降級或停用時呼叫，避免兩個操作同時把最後一位 super_admin
        降光。鎖定隨交易結束釋放。
        """

        stmt = (
            select(AdminUser)
            .where(
                AdminUser.role == "super_admin",
                AdminUser.status != "I",
            )
            .with_for_update()
        )
        return list(self.session.scalars(stmt))

    def add(self, admin: AdminUser) -> None:
        """加入新管理員，交易由 service 提交。

        立刻 flush 是為了拿到 `admin_id`：稽核紀錄要用它當 `target_id`，
        否則新建帳號的稽核會是空的。
        """

        self.session.add(admin)
        self.session.flush()


class AdminSessionRepository:
    """操作 `wow.admin_sessions`。"""

    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, admin_session: AdminSession) -> None:
        """加入登入紀錄，不在此提交交易。"""

        self.session.add(admin_session)

    def get_active_by_token_hash(self, token_hash: str) -> AdminSession | None:
        """只回傳未撤銷且尚未到期的紀錄。"""

        now = datetime.now(timezone.utc)
        stmt = select(AdminSession).where(
            AdminSession.token_hash == token_hash,
            AdminSession.revoked_at.is_(None),
            AdminSession.expires_at > now,
        )
        return self.session.scalar(stmt)

    def revoke(self, admin_session: AdminSession) -> None:
        """撤銷單一登入紀錄（登出用）。"""

        admin_session.revoked_at = datetime.now(timezone.utc)

    def revoke_others(self, admin_id: int, keep_session_id) -> None:
        """撤銷某位管理員「除了目前這台」以外的登入紀錄（改密碼時使用）。"""

        now = datetime.now(timezone.utc)
        stmt = (
            update(AdminSession)
            .where(
                AdminSession.admin_id == admin_id,
                AdminSession.revoked_at.is_(None),
                AdminSession.session_id != keep_session_id,
            )
            .values(revoked_at=now)
        )
        self.session.execute(stmt)

    def revoke_all_for_admin(self, admin_id: int) -> None:
        """撤銷某位管理員的全部登入紀錄（停用、改角色、改密碼時使用）。"""

        now = datetime.now(timezone.utc)
        stmt = (
            update(AdminSession)
            .where(
                AdminSession.admin_id == admin_id,
                AdminSession.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        self.session.execute(stmt)


class AdminAuditRepository:
    """操作 `wow.admin_audit_log`。"""

    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, entry: AdminAuditLog) -> None:
        """加入稽核紀錄，交易由呼叫端提交。"""

        self.session.add(entry)

    def list_entries(
        self,
        *,
        action: str | None = None,
        admin_id: int | None = None,
        created_from: datetime | None = None,
        created_to: datetime | None = None,
        exclude_actions: tuple[str, ...] = (),
        limit: int = 50,
        offset: int = 0,
    ) -> list[AdminAuditLog]:
        """依條件列出稽核紀錄，新的在前。"""

        stmt = (
            select(AdminAuditLog)
            .where(*self._conditions(action, admin_id, created_from, created_to, exclude_actions))
            .order_by(AdminAuditLog.created_at.desc(), AdminAuditLog.audit_id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.session.scalars(stmt))

    def count_entries(
        self,
        *,
        action: str | None = None,
        admin_id: int | None = None,
        created_from: datetime | None = None,
        created_to: datetime | None = None,
        exclude_actions: tuple[str, ...] = (),
    ) -> int:
        stmt = select(func.count()).select_from(AdminAuditLog).where(
            *self._conditions(action, admin_id, created_from, created_to, exclude_actions)
        )
        return int(self.session.scalar(stmt) or 0)

    @staticmethod
    def _conditions(
        action: str | None,
        admin_id: int | None,
        created_from: datetime | None,
        created_to: datetime | None,
        exclude_actions: tuple[str, ...],
    ) -> list:
        conditions: list = []
        if action:
            conditions.append(AdminAuditLog.action == action)
        if exclude_actions:
            conditions.append(AdminAuditLog.action.not_in(exclude_actions))
        if admin_id is not None:
            conditions.append(AdminAuditLog.admin_id == admin_id)
        if created_from is not None:
            conditions.append(AdminAuditLog.created_at >= created_from)
        if created_to is not None:
            conditions.append(AdminAuditLog.created_at <= created_to)
        return conditions
