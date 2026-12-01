"""管理後台測試用的假 repository 與工具，不被 pytest 收集。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from backend.models.admin import AdminSession, AdminUser
from backend.security.passwords import hash_password

# 測試用密碼；真正的雜湊只在需要驗證 Argon2 行為的測試建立一次。
PASSWORD = "wow-admin-test-password"


def make_admin(
    *,
    admin_id: int = 1,
    email: str = "ops@wow.idv.tw",
    display_name: str = "測試管理員",
    role: str = "super_admin",
    status: str = "A",
    password: str = PASSWORD,
    password_hash: str | None = None,
    failed_attempts: int = 0,
    locked_until: datetime | None = None,
) -> AdminUser:
    now = datetime.now(timezone.utc)
    return AdminUser(
        admin_id=admin_id,
        email=email,
        display_name=display_name,
        role=role,
        status=status,
        password_hash=password_hash or hash_password(password),
        failed_attempts=failed_attempts,
        locked_until=locked_until,
        must_change_password=False,
        password_expires_at=now + timedelta(days=90),
        password_changed_at=now,
        created_at=now,
    )


def make_session(
    session: AdminSession,
    *,
    last_seen_at: datetime | None = None,
) -> AdminSession:
    now = datetime.now(timezone.utc)
    session.created_at = session.created_at or now
    session.last_seen_at = last_seen_at or session.last_seen_at or now
    return session


class FakeAdminRepository:
    def __init__(self, rows: list[AdminUser] | None = None) -> None:
        self.rows = list(rows or [])

    def get_by_email(self, email: str, *, for_update: bool = False):
        for row in self.rows:
            if row.email.lower() == email.lower():
                return row
        return None

    def get_by_id(self, admin_id: int, *, for_update: bool = False):
        for row in self.rows:
            if row.admin_id == admin_id:
                return row
        return None

    def list_all(self):
        return sorted(self.rows, key=lambda row: row.admin_id)

    def lock_active_super_admins(self):
        return [
            row
            for row in self.rows
            if row.role == "super_admin" and row.status != "I"
        ]

    def add(self, admin: AdminUser) -> None:
        if admin.admin_id is None:
            admin.admin_id = max((row.admin_id for row in self.rows), default=0) + 1
        self.rows.append(admin)


class FakeSessionRepository:
    def __init__(self) -> None:
        self.rows: list[AdminSession] = []

    def add(self, admin_session: AdminSession) -> None:
        # 真實資料庫由 default 產生 UUID；假物件也要有，revoke_others 才分得出
        # 「哪一台」。
        if admin_session.session_id is None:
            admin_session.session_id = uuid4()
        self.rows.append(admin_session)

    def get_active_by_token_hash(self, token_hash: str):
        now = datetime.now(timezone.utc)
        for row in self.rows:
            if (
                row.token_hash == token_hash
                and row.revoked_at is None
                and row.expires_at > now
            ):
                return row
        return None

    def revoke(self, admin_session: AdminSession) -> None:
        admin_session.revoked_at = datetime.now(timezone.utc)

    def revoke_all_for_admin(self, admin_id: int) -> None:
        now = datetime.now(timezone.utc)
        for row in self.rows:
            if row.admin_id == admin_id and row.revoked_at is None:
                row.revoked_at = now

    def revoke_others(self, admin_id: int, keep_session_id) -> None:
        """撤銷除了目前這台以外的登入（改密碼用）。"""

        now = datetime.now(timezone.utc)
        for row in self.rows:
            if (
                row.admin_id == admin_id
                and row.revoked_at is None
                and row.session_id != keep_session_id
            ):
                row.revoked_at = now


class FakeAuditRepository:
    def __init__(self) -> None:
        self.entries = []

    def add(self, entry) -> None:
        self.entries.append(entry)

    def actions(self) -> list[str]:
        return [entry.action for entry in self.entries]

    def details(self) -> list[dict]:
        return [entry.detail for entry in self.entries]


class FakeUnitOfWork:
    def __init__(self) -> None:
        self.commits = 0
        self.rollbacks = 0

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1
