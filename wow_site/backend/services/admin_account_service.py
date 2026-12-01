"""管理員帳號的維護流程：建立、改角色、停用／啟用、重設密碼。

目前由 `scripts/admin_cli.py` 使用；之後的管理員管理頁面也接這裡，避免 CLI
與 API 各寫一套規則。所有操作都會寫稽核紀錄。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from pydantic import EmailStr, TypeAdapter, ValidationError

from backend.config.settings import Settings
from backend.models.admin import AdminAuditLog, AdminUser
from backend.persistence.db.transaction import Transactional
from backend.persistence.db.unit_of_work import UnitOfWork
from backend.repositories.protocols import (
    AdminAuditRepositoryProtocol,
    AdminSessionRepositoryProtocol,
    AdminUserRepositoryProtocol,
)
from backend.security.admin_permissions import Role, parse_role
from backend.security.passwords import generate_password, hash_password
from backend.services.admin_errors import (
    AdminAccountExistsError,
    AdminNotFoundError,
    LastSuperAdminError,
    WeakAdminPasswordError,
)

_EMAIL = TypeAdapter(EmailStr)


class AdminAccountService:
    """管理員帳號的維護者。"""

    def __init__(
        self,
        admins: AdminUserRepositoryProtocol,
        sessions: AdminSessionRepositoryProtocol,
        audits: AdminAuditRepositoryProtocol,
        uow: UnitOfWork,
        settings: Settings,
    ) -> None:
        self.admins = admins
        self.sessions = sessions
        self.audits = audits
        self.uow = uow
        self.settings = settings

    # ---- 共用檢查 ----

    def _normalize_email(self, email: str) -> str:
        """檢查 Email 格式並轉小寫。"""

        try:
            return str(_EMAIL.validate_python(email)).lower()
        except ValidationError as error:
            raise ValueError("Email 格式不正確") from error

    def _check_password(self, password: str) -> None:
        if len(password) < self.settings.admin_min_password_length:
            raise WeakAdminPasswordError(
                f"密碼至少需要 {self.settings.admin_min_password_length} 個字元"
            )

    def _get_or_raise(self, email: str, *, for_update: bool = False) -> AdminUser:
        admin = self.admins.get_by_email(email, for_update=for_update)
        if admin is None:
            raise AdminNotFoundError("找不到這個管理員帳號")
        return admin

    def _ensure_another_super_admin(self, admin: AdminUser) -> None:
        """降級或停用前，確認還有其他啟用中的 super_admin。

        先鎖定所有 super_admin 資料列，避免兩個操作同時把最後一位降光。
        """

        if admin.role != Role.SUPER_ADMIN.value:
            return

        others = [
            row
            for row in self.admins.lock_active_super_admins()
            if row.admin_id != admin.admin_id
        ]
        if not others:
            raise LastSuperAdminError(
                "不可降級或停用最後一位啟用中的超級管理員"
            )

    def _audit(
        self,
        action: str,
        *,
        admin: AdminUser,
        actor: str,
        actor_admin_id: int | None = None,
        detail: dict | None = None,
    ) -> None:
        """寫稽核。

        `admin_id` 記「做這件事的人」：從後台操作時是操作者，CLI 沒有操作者
        就退回被操作的帳號（維持原本行為）。被操作的對象放在 `target_email`。
        """

        self.audits.add(
            AdminAuditLog(
                admin_id=(
                    actor_admin_id if actor_admin_id is not None else admin.admin_id
                ),
                action=action,
                target_type="admin_user",
                target_id=str(admin.admin_id),
                detail={
                    "actor": actor,
                    "target_email": admin.email,
                    **(detail or {}),
                },
            )
        )

    def _set_password(self, admin: AdminUser, password: str, *, now: datetime) -> None:
        """換上新密碼，並要求下次登入先改掉。"""

        admin.password_hash = hash_password(password)
        admin.password_changed_at = now
        admin.password_expires_at = now + timedelta(
            days=self.settings.admin_password_ttl_days
        )
        admin.must_change_password = True
        admin.failed_attempts = 0
        admin.locked_until = None

    def _generated_password(self) -> str:
        return generate_password(self.settings.admin_initial_password_length)

    # ---- 操作 ----

    def list_admins(self) -> list[AdminUser]:
        """列出所有管理員。"""

        return self.admins.list_all()

    def get_admin(self, admin_id: int) -> AdminUser:
        """依編號取得帳號；API 的路徑參數用編號，service 其餘方法用 Email。"""

        admin = self.admins.get_by_id(admin_id)
        if admin is None:
            raise AdminNotFoundError("找不到這個管理員帳號")
        return admin

    @Transactional()
    def create(
        self,
        *,
        email: str,
        display_name: str,
        password: str,
        role: Role,
        actor: str = "cli",
        actor_admin_id: int | None = None,
    ) -> AdminUser:
        """建立管理員帳號。Email 不分大小寫唯一。

        不論是 CLI 還是後台建立，第一次登入都會被要求修改密碼。
        """

        return self._create(
            email=email,
            display_name=display_name,
            password=password,
            role=role,
            actor=actor,
            actor_admin_id=actor_admin_id,
        )

    @Transactional()
    def create_generated(
        self,
        *,
        email: str,
        display_name: str,
        role: Role,
        actor: str = "api",
        actor_admin_id: int | None = None,
    ) -> tuple[AdminUser, str]:
        """建立帳號並回傳一次性密碼（只顯示這一次）。"""

        password = self._generated_password()
        admin = self._create(
            email=email,
            display_name=display_name,
            password=password,
            role=role,
            actor=actor,
            actor_admin_id=actor_admin_id,
        )
        return admin, password

    def _create(
        self,
        *,
        email: str,
        display_name: str,
        password: str,
        role: Role,
        actor: str,
        actor_admin_id: int | None,
    ) -> AdminUser:
        email = self._normalize_email(email)
        self._check_password(password)

        display_name = display_name.strip()
        if not display_name:
            raise ValueError("顯示名稱不可為空")

        if self.admins.get_by_email(email) is not None:
            raise AdminAccountExistsError("這個 Email 已經有管理員帳號")

        now = datetime.now(timezone.utc)
        admin = AdminUser(
            email=email,
            display_name=display_name[:50],
            password_hash=hash_password(password),
            role=Role(role).value,
            status="A",
            created_at=now,
            password_changed_at=now,
            must_change_password=True,
            password_expires_at=now
            + timedelta(days=self.settings.admin_password_ttl_days),
        )
        self.admins.add(admin)

        self._audit(
            "admin.account.create",
            admin=admin,
            actor=actor,
            actor_admin_id=actor_admin_id,
            detail={"email": email, "role": Role(role).value},
        )
        return admin

    @Transactional()
    def set_role(
        self,
        *,
        email: str,
        role: Role,
        actor: str = "cli",
        actor_admin_id: int | None = None,
    ) -> AdminUser:
        """改變角色；會撤銷該帳號所有登入紀錄，讓新權限立即生效。"""

        admin = self._get_or_raise(self._normalize_email(email), for_update=True)
        new_role = Role(role)

        if admin.role == new_role.value:
            return admin

        if new_role is not Role.SUPER_ADMIN:
            self._ensure_another_super_admin(admin)

        previous = admin.role
        admin.role = new_role.value
        self.sessions.revoke_all_for_admin(admin.admin_id)

        self._audit(
            "admin.account.role_change",
            admin=admin,
            actor=actor,
            actor_admin_id=actor_admin_id,
            detail={"from": previous, "to": new_role.value},
        )
        return admin

    @Transactional()
    def set_status(
        self,
        *,
        email: str,
        enabled: bool,
        actor: str = "cli",
        actor_admin_id: int | None = None,
    ) -> AdminUser:
        """啟用或停用帳號；停用時一併撤銷登入紀錄。"""

        admin = self._get_or_raise(self._normalize_email(email), for_update=True)

        if not enabled:
            self._ensure_another_super_admin(admin)

        target = "A" if enabled else "I"
        if admin.status == target:
            return admin

        admin.status = target
        if not enabled:
            self.sessions.revoke_all_for_admin(admin.admin_id)

        self._audit(
            "admin.account.enable" if enabled else "admin.account.disable",
            admin=admin,
            actor=actor,
            actor_admin_id=actor_admin_id,
            detail={},
        )
        return admin

    @Transactional()
    def reset_password(
        self,
        *,
        email: str,
        password: str,
        actor: str = "cli",
        actor_admin_id: int | None = None,
    ) -> AdminUser:
        """重設密碼，並撤銷該帳號所有登入紀錄。"""

        return self._reset(
            email=email,
            password=password,
            actor=actor,
            actor_admin_id=actor_admin_id,
        )

    @Transactional()
    def reset_password_generated(
        self,
        *,
        email: str,
        actor: str = "api",
        actor_admin_id: int | None = None,
    ) -> tuple[AdminUser, str]:
        """重設成一次性密碼並回傳（只顯示這一次）。"""

        password = self._generated_password()
        admin = self._reset(
            email=email,
            password=password,
            actor=actor,
            actor_admin_id=actor_admin_id,
        )
        return admin, password

    def _reset(
        self,
        *,
        email: str,
        password: str,
        actor: str,
        actor_admin_id: int | None,
    ) -> AdminUser:
        admin = self._get_or_raise(self._normalize_email(email), for_update=True)
        self._check_password(password)

        self._set_password(admin, password, now=datetime.now(timezone.utc))
        if admin.status == "L":
            admin.status = "A"

        self.sessions.revoke_all_for_admin(admin.admin_id)

        self._audit(
            "admin.account.password_reset",
            admin=admin,
            actor=actor,
            actor_admin_id=actor_admin_id,
        )
        return admin

    @Transactional()
    def force_password_change(
        self,
        *,
        email: str,
        actor: str = "api",
        actor_admin_id: int | None = None,
    ) -> AdminUser:
        """要求該帳號下次登入先改密碼（不改密碼本身）。"""

        admin = self._get_or_raise(self._normalize_email(email), for_update=True)

        admin.must_change_password = True
        self.sessions.revoke_all_for_admin(admin.admin_id)

        self._audit(
            "admin.account.force_password_change",
            admin=admin,
            actor=actor,
            actor_admin_id=actor_admin_id,
        )
        return admin


def role_from_text(value: str) -> Role:
    """把 CLI 輸入的角色字串轉成 `Role`，不認得時丟 `ValueError`。"""

    role = parse_role(value)
    if role is None:
        allowed = "、".join(role.value for role in Role)
        raise ValueError(f"角色必須是 {allowed} 之一")
    return role
