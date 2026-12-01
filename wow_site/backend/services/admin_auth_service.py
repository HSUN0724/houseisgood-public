"""管理員登入、登出與身分確認。

流程與 `AuthService` 相同：先提交失敗次數或登入紀錄，再回報錯誤，因此
`login` 不使用 `@Transactional()`。錯誤一律轉成同一則訊息，不透露帳號是否
存在、是否被停用或鎖定。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from functools import lru_cache

from backend.config.settings import Settings
from backend.models.admin import AdminAuditLog, AdminSession, AdminUser
from backend.persistence.db.transaction import Transactional
from backend.persistence.db.unit_of_work import UnitOfWork
from backend.repositories.protocols import (
    AdminAuditRepositoryProtocol,
    AdminSessionRepositoryProtocol,
    AdminUserRepositoryProtocol,
)
from backend.security.admin_permissions import (
    Perm,
    Role,
    parse_role,
    permissions_for,
)
from backend.security.passwords import hash_password, needs_rehash, verify_password
from backend.security.tokens import generate_token, hash_token
from backend.services.admin_errors import (
    AdminNotAuthenticatedError,
    InvalidAdminCredentialsError,
    WeakAdminPasswordError,
    WrongAdminPasswordError,
)

INVALID_CREDENTIALS_MESSAGE = "電子郵件或密碼不正確"


@lru_cache(maxsize=1)
def _timing_equalizer_hash() -> str:
    """帳號不存在時用來消耗相近時間的假雜湊。

    延遲計算：只有真的遇到不存在的帳號才會付出 Argon2 的成本，模組匯入
    時不會變慢。
    """

    return hash_password("wow-admin-timing-equalizer")


def _password_state(admin, now: datetime) -> tuple[bool, bool]:
    """回傳 (必須改密碼, 已過期)。

    「必須改密碼」與「已過期」走同一條路徑：登入可以成功，但後台其他 API
    一律 403，只能先改密碼。分開回傳是為了畫面訊息可以講清楚。
    """

    expires_at = getattr(admin, "password_expires_at", None)
    expired = expires_at is not None and expires_at <= now
    must_change = bool(getattr(admin, "must_change_password", False)) or expired
    return must_change, expired


@dataclass(frozen=True)
class AdminPrincipal:
    """已通過驗證的管理員，附上換算好的權限。"""

    admin_id: int
    email: str
    display_name: str
    role: Role
    permissions: frozenset[Perm]
    #: 新帳號、被重設或被強制變更：登入後只能改密碼。
    must_change_password: bool = False
    #: 密碼已過期（同樣只能改密碼，但訊息不同）。
    password_expired: bool = False


@dataclass(frozen=True)
class AdminLoginResult:
    """登入成功的內部結果，原始 token 只供 router 設定 Cookie。"""

    admin_id: int
    email: str
    display_name: str
    role: Role
    expires_in_seconds: int

    # 避免印出結果物件時，一併顯示登入憑證。
    session_token: str = field(repr=False)

    #: 登入成功，但必須先改密碼才能使用後台。
    must_change_password: bool = False
    password_expired: bool = False


class AdminAuthService:
    """管理員登入流程的協調者。"""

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

    # ---- 登入 ----

    def login(
        self,
        *,
        email: str,
        password: str,
        ip: str | None = None,
        user_agent: str | None = None,
    ) -> AdminLoginResult:
        """核對帳密；成功時建立登入紀錄並回傳原始 token。"""

        email = email.lower()
        now = datetime.now(timezone.utc)

        admin: AdminUser | None = None
        pending_error: InvalidAdminCredentialsError | None = None
        result: AdminLoginResult | None = None
        failure_reason = ""

        try:
            admin = self.admins.get_by_email(email, for_update=True)

            if admin is None:
                # 帳號不存在時也跑一次雜湊比對，讓回應時間與密碼錯誤相近。
                verify_password(password, _timing_equalizer_hash())
                failure_reason = "unknown_email"
                pending_error = InvalidAdminCredentialsError(
                    INVALID_CREDENTIALS_MESSAGE
                )

            elif admin.status == "I":
                failure_reason = "disabled"
                pending_error = InvalidAdminCredentialsError(
                    INVALID_CREDENTIALS_MESSAGE
                )

            elif admin.status == "L" and (
                admin.locked_until is None or admin.locked_until > now
            ):
                failure_reason = "locked"
                pending_error = InvalidAdminCredentialsError(
                    INVALID_CREDENTIALS_MESSAGE
                )

            elif not verify_password(password, admin.password_hash):
                # 鎖定到期，或本來就正常：累計失敗次數。
                if admin.status == "L":
                    admin.status = "A"
                    admin.locked_until = None
                    admin.failed_attempts = 0

                admin.failed_attempts += 1
                if admin.failed_attempts >= self.settings.admin_login_max_attempts:
                    admin.status = "L"
                    admin.locked_until = now + timedelta(
                        seconds=self.settings.admin_login_lock_seconds
                    )

                failure_reason = "bad_password"
                pending_error = InvalidAdminCredentialsError(
                    INVALID_CREDENTIALS_MESSAGE
                )

            else:
                admin.failed_attempts = 0
                admin.locked_until = None
                admin.status = "A"
                admin.last_login_at = now

                # 參數升級後，順手把舊雜湊換掉。
                if needs_rehash(admin.password_hash):
                    admin.password_hash = hash_password(password)
                    admin.password_changed_at = now

                ttl = self.settings.admin_session_ttl_seconds
                token = generate_token()

                self.sessions.add(
                    AdminSession(
                        admin_id=admin.admin_id,
                        token_hash=hash_token(token),
                        ip=ip,
                        user_agent=user_agent,
                        created_at=now,
                        last_seen_at=now,
                        expires_at=now + timedelta(seconds=ttl),
                    )
                )

                role = parse_role(admin.role)
                if role is None:
                    # 資料庫裡的角色不認得：視同帳號不可用，不建立 session。
                    self.sessions.revoke_all_for_admin(admin.admin_id)
                    failure_reason = "unknown_role"
                    pending_error = InvalidAdminCredentialsError(
                        INVALID_CREDENTIALS_MESSAGE
                    )
                else:
                    must_change, expired = _password_state(admin, now)
                    result = AdminLoginResult(
                        admin_id=admin.admin_id,
                        email=admin.email,
                        display_name=admin.display_name,
                        role=role,
                        expires_in_seconds=ttl,
                        session_token=token,
                        must_change_password=must_change,
                        password_expired=expired,
                    )

            self.audits.add(
                AdminAuditLog(
                    admin_id=admin.admin_id if admin is not None else None,
                    action=(
                        "admin.login.success"
                        if result is not None
                        else "admin.login.failure"
                    ),
                    target_type="admin_user",
                    target_id=str(admin.admin_id) if admin is not None else None,
                    detail=(
                        {"role": result.role.value}
                        if result is not None
                        else {"email": email, "reason": failure_reason}
                    ),
                    ip=ip,
                )
            )

            self.uow.commit()

        except Exception:
            self.uow.rollback()
            raise

        # 失敗計數提交成功後，才回報錯誤。
        if pending_error is not None:
            raise pending_error

        if result is None:
            raise RuntimeError("管理員登入流程未產生結果")

        return result

    # ---- 每次請求的身分確認 ----

    def authenticate(self, session_token: str) -> AdminPrincipal:
        """依 Cookie 憑證確認身分，並更新閒置時間。"""

        if not session_token:
            raise AdminNotAuthenticatedError("請先登入")

        session = self.sessions.get_active_by_token_hash(
            hash_token(session_token)
        )
        if session is None:
            raise AdminNotAuthenticatedError("登入已失效，請重新登入")

        admin = self.admins.get_by_id(session.admin_id)

        # 停用中的帳號不能繼續使用原本的登入資格。
        if admin is None or admin.status != "A":
            raise AdminNotAuthenticatedError("登入已失效，請重新登入")

        role = parse_role(admin.role)
        if role is None:
            raise AdminNotAuthenticatedError("登入已失效，請重新登入")

        now = datetime.now(timezone.utc)
        idle_seconds = (now - session.last_seen_at).total_seconds()

        if idle_seconds >= self.settings.admin_session_idle_seconds:
            # 閒置過久：直接撤銷，避免拖到絕對效期。
            session.revoked_at = now
            self.uow.commit()
            raise AdminNotAuthenticatedError("閒置過久，請重新登入")

        # 不是每個請求都寫入，避免每個 API 呼叫都產生一次 UPDATE。
        if idle_seconds >= self.settings.admin_session_touch_seconds:
            session.last_seen_at = now
            self.uow.commit()

        must_change, expired = _password_state(admin, now)
        return AdminPrincipal(
            admin_id=admin.admin_id,
            email=admin.email,
            display_name=admin.display_name,
            role=role,
            permissions=permissions_for(role),
            must_change_password=must_change,
            password_expired=expired,
        )

    # ---- 變更自己的密碼 ----

    @Transactional()
    def change_password(
        self,
        session_token: str,
        *,
        current_password: str,
        new_password: str,
        ip: str | None = None,
    ) -> None:
        """自己改密碼：驗證目前密碼、換掉雜湊、撤銷其他裝置。

        目前這台裝置保留登入，其他裝置會被登出（密碼換了代表舊憑證不該再用）。
        """

        if not session_token:
            raise AdminNotAuthenticatedError("請先登入")

        session = self.sessions.get_active_by_token_hash(
            hash_token(session_token)
        )
        if session is None:
            raise AdminNotAuthenticatedError("登入已失效，請重新登入")

        admin = self.admins.get_by_id(session.admin_id)
        if admin is None or admin.status != "A":
            raise AdminNotAuthenticatedError("登入已失效，請重新登入")

        if not verify_password(current_password, admin.password_hash):
            raise WrongAdminPasswordError("目前的密碼不正確")

        if len(new_password) < self.settings.admin_min_password_length:
            raise WeakAdminPasswordError(
                f"新密碼至少需要 {self.settings.admin_min_password_length} 個字元"
            )
        if new_password == current_password:
            raise WeakAdminPasswordError("新密碼不可與目前密碼相同")

        now = datetime.now(timezone.utc)
        admin.password_hash = hash_password(new_password)
        admin.password_changed_at = now
        admin.password_expires_at = now + timedelta(
            days=self.settings.admin_password_ttl_days
        )
        admin.must_change_password = False
        admin.failed_attempts = 0
        admin.locked_until = None

        self.sessions.revoke_others(admin.admin_id, session.session_id)

        self.audits.add(
            AdminAuditLog(
                admin_id=admin.admin_id,
                action="admin.password.change",
                target_type="admin_user",
                target_id=str(admin.admin_id),
                detail={},
                ip=ip,
            )
        )

    # ---- 登出 ----

    @Transactional()
    def logout(
        self,
        session_token: str,
        *,
        ip: str | None = None,
    ) -> None:
        """撤銷目前的登入紀錄；沒有憑證時也視為完成。"""

        if not session_token:
            return

        session = self.sessions.get_active_by_token_hash(
            hash_token(session_token)
        )
        if session is None:
            return

        self.sessions.revoke(session)
        self.audits.add(
            AdminAuditLog(
                admin_id=session.admin_id,
                action="admin.logout",
                target_type="admin_user",
                target_id=str(session.admin_id),
                detail={},
                ip=ip,
            )
        )
