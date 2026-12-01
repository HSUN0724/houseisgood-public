"""Repository 的契約層（Protocol）。

**界線聲明（重要）**：此協定的方法回傳 SQLAlchemy ORM 實體（例如
``House``）。因此它的用途是「契約文件 + 靜態型別檢查」，**不具更換
持久化技術的能力**——任何替代實作仍必須產出相同的 ORM 物件。

更換資料庫或 schema 並不需要這個協定：repository 只使用
``select`` / ``func.count()`` / ``group_by`` / ``limit`` / ``offset`` 等
可攜建構，SQLAlchemy 本身就是那層抽象。

換框架／換 ORM（例如改走 raw SQL、或其他 ORM）時再考慮真正的 DTO 解耦。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol
from backend.models.user import EmailVerification, User, UserSession

if TYPE_CHECKING:  # pragma: no cover - 僅供型別檢查
    from backend.models.admin import AdminAuditLog, AdminSession, AdminUser
    from backend.models.user import (
        EmailVerification,
        PasswordResetToken,
        User,
        UserSession,
)


class DetectionRepositoryProtocol(Protocol):
    """偵測服務所需的圖片查詢介面。"""

    def image_url(self, house_id: int, sort_order: int) -> "str | None": ...


class EmailVerificationRepositoryProtocol(Protocol):
    """
    定義 Email 驗證資料的存取介面。

    service 透過這些方法操作資料，
    不需要直接撰寫 SQLAlchemy 查詢。
    """

    def get_by_email(
        self,
        email: str,
        *,
        for_update: bool = False,
    ) -> "EmailVerification | None":
        """
        依 Email 取得目前的驗證紀錄。

        找不到時回傳 None。

        for_update=True 表示要求鎖定查到的資料列，
        供驗證、重寄與完成註冊時協調同時發生的操作。
        鎖定會隨交易結束釋放。
        """
        ...

    def add(self, verification: "EmailVerification") -> None:
        """
        將新的驗證紀錄加入資料庫 Session。

        此處不提交交易；
        最後由 service 搭配 UnitOfWork 決定提交或回滾。
        """
        ...

class UserRepositoryProtocol(Protocol):
    """約定會員資料的查詢與新增方法。"""

    def get_by_email(
        self,
        email: str,
        *,
        for_update: bool = False,
    ) -> "User | None":
        """依 Email 查詢會員，需要時鎖定資料列。"""
        ...

    def get_by_id(
        self,
        user_id: int,
        *,
        for_update: bool = False,
    ) -> "User | None":
        """依會員編號查詢，需要時鎖定資料列。"""
        ...

    def add(self, user: "User") -> None:
        """加入新會員，交易由 service 負責提交。"""
        ...

class SessionRepositoryProtocol(Protocol):
    """會員登入紀錄的資料存取介面。"""

    def add(self, session: "UserSession") -> None:
        """新增登入紀錄，不在此處提交交易。"""
        ...

    def get_active_by_token_hash(
        self,
        token_hash: str,
    ) -> "UserSession | None":
        """查詢未過期、未撤銷的登入紀錄。"""
        ...

    def revoke_all_for_user(self, user_id: int) -> None:
        """撤銷會員的全部登入紀錄，供重設密碼使用。"""
        ...

class PasswordResetRepositoryProtocol(Protocol):
    """重設密碼憑證的資料存取介面。"""

    def add(self, token: "PasswordResetToken") -> None:
        """加入新憑證，不在這裡提交交易。"""
        ...

    def get_by_token_hash(
        self,
        token_hash: str,
        *,
        for_update: bool = False,
    ) -> "PasswordResetToken | None":
        """依 token 雜湊查詢，需要時鎖定資料列。"""
        ...

class AdminUserRepositoryProtocol(Protocol):
    """管理員帳號的資料存取介面。"""

    def get_by_email(
        self,
        email: str,
        *,
        for_update: bool = False,
    ) -> "AdminUser | None":
        """依 Email 查詢管理員，需要時鎖定資料列。"""
        ...

    def get_by_id(
        self,
        admin_id: int,
        *,
        for_update: bool = False,
    ) -> "AdminUser | None":
        """依編號查詢管理員，需要時鎖定資料列。"""
        ...

    def list_all(self) -> "list[AdminUser]":
        """列出所有管理員。"""
        ...

    def lock_active_super_admins(self) -> "list[AdminUser]":
        """鎖定所有啟用中的 super_admin，供「不可移除最後一位」檢查。"""
        ...

    def add(self, admin: "AdminUser") -> None:
        """加入新管理員，交易由 service 提交。"""
        ...


class AdminSessionRepositoryProtocol(Protocol):
    """管理員登入紀錄的資料存取介面。"""

    def add(self, admin_session: "AdminSession") -> None:
        """新增登入紀錄，不在此提交交易。"""
        ...

    def get_active_by_token_hash(
        self,
        token_hash: str,
    ) -> "AdminSession | None":
        """查詢未過期、未撤銷的登入紀錄。"""
        ...

    def revoke(self, admin_session: "AdminSession") -> None:
        """撤銷單一登入紀錄。"""
        ...

    def revoke_all_for_admin(self, admin_id: int) -> None:
        """撤銷某位管理員的全部登入紀錄。"""
        ...


class AdminAuditRepositoryProtocol(Protocol):
    """稽核紀錄的資料存取介面。"""

    def add(self, entry: "AdminAuditLog") -> None:
        """加入稽核紀錄，交易由呼叫端提交。"""
        ...
