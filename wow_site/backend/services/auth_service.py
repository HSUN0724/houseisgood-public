"""會員業務流程：協調資料存取、安全工具與寄信。"""
import hmac
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from math import ceil

from backend.security.passwords import hash_password, verify_password
from backend.config.settings import Settings
from backend.models.user import (
    EmailVerification,
    PasswordResetToken,
    User,
    UserSession,
)
from backend.persistence.db.transaction import Transactional
from backend.persistence.db.unit_of_work import UnitOfWork
from backend.persistence.mail.base import MailSender
from backend.repositories.protocols import (
    EmailVerificationRepositoryProtocol,
    UserRepositoryProtocol,
    SessionRepositoryProtocol,
    PasswordResetRepositoryProtocol,
)
from backend.security.tokens import (
    generate_token,
    generate_verification_code,
    hash_token,
    hash_verification_code,
    verify_verification_code,
)
from backend.services.auth_errors import (
    EmailAlreadyRegisteredError,
    VerificationResendTooSoonError,
    InvalidVerificationCodeError,
    RegistrationNotVerifiedError,
    VerificationAttemptsExceededError,
    VerificationCodeExpiredError,
    InvalidCredentialsError,
    AccountUnavailableError,
    NotAuthenticatedError,
    InvalidPasswordResetTokenError,
)
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit



@dataclass(frozen=True)
class SendRegistrationCodeResult:
    """
    service 交給 router 的內部結果，不直接當作 API JSON 回傳。

    flow_token 之後由 router 放進 HttpOnly Cookie，
    不回傳驗證碼，也不讓前端 JavaScript 讀取流程憑證。
    """

    flow_token: str
    expires_in_seconds: int

@dataclass(frozen=True)
class LoginResult:
    """登入成功的內部結果，原始 token 只供 router 設定 Cookie。"""

    user_id: int
    nickname: str
    email: str
    expires_in_seconds: int

    # 避免印出結果物件時，一併顯示登入憑證。
    session_token: str = field(repr=False)
    is_landlord: bool = False

@dataclass(frozen=True)
class CurrentUserResult:
    """供 API 回傳的公開會員資料，不包含密碼與登入憑證。"""

    user_id: int
    nickname: str
    email: str
    is_landlord: bool = False

class AuthService:
    """會員功能的流程協調者。"""

    def __init__(
        self,
        users: UserRepositoryProtocol,
        verifications: EmailVerificationRepositoryProtocol,
        sessions: SessionRepositoryProtocol,
        mail_sender: MailSender,
        uow: UnitOfWork,
        settings: Settings,
        password_resets: PasswordResetRepositoryProtocol,
    ) -> None:
        # 工具由外部注入，不在 service 自行建立資料庫連線。
        """接收外部組裝好的工具，共用同一次資料庫交易。"""
        self.users = users
        self.verifications = verifications
        self.sessions = sessions
        self.password_resets = password_resets
        self.mail_sender = mail_sender
        self.uow = uow
        self.settings = settings
    @Transactional()
    def send_registration_code(
        self,
        email: str,
    ) -> SendRegistrationCodeResult:
        """
        檢查寄送資格，建立或更新驗證紀錄，再寄出驗證碼。

        正常完成後由 Transactional 提交；
        發生例外時，由它回滾資料庫變更。
        """

        email = email.lower()
        secret = self.settings.auth_code_secret.get_secret_value()

        if not secret:
            raise ValueError("尚未設定 AUTH_CODE_SECRET")

        # 已有帳號的 Email 不再進行註冊驗證。
        if self.users.get_by_email(email) is not None:
            raise EmailAlreadyRegisteredError("此電子郵件已被使用")

        # 鎖定已存在的紀錄，協調同一 Email 的重寄操作。
        record = self.verifications.get_by_email(
            email,
            for_update=True,
        )

        # 取得鎖之後再讀時間，避免等待鎖期間造成時間判斷失準。
        now = datetime.now(timezone.utc)

        if record is not None:
            next_send_at = record.last_sent_at + timedelta(
                seconds=self.settings.auth_code_resend_seconds
            )

            if now < next_send_at:
                remaining = ceil((next_send_at - now).total_seconds())
                raise VerificationResendTooSoonError(remaining)

        code = generate_verification_code()
        flow_token = generate_token()
        ttl = self.settings.auth_code_ttl_seconds

        code_hash = hash_verification_code(email, code, secret)
        flow_hash = hash_token(flow_token)
        expires_at = now + timedelta(seconds=ttl)

        if record is None:
            # 第一次寄送：建立驗證紀錄。
            record = EmailVerification(
                email=email,
                code_hash=code_hash,
                flow_token_hash=flow_hash,
                expires_at=expires_at,
                last_sent_at=now,
                failed_attempts=0,
            )
            self.verifications.add(record)
        else:
            # 重新寄送：替換驗證碼與流程憑證。
            # 舊的驗證碼、驗證成功資格都會失效。
            record.code_hash = code_hash
            record.flow_token_hash = flow_hash
            record.expires_at = expires_at
            record.last_sent_at = now
            record.failed_attempts = 0
            record.verified_at = None
            record.consumed_at = None

        self.mail_sender.send_registration_code(
            email=email,
            code=code,
            expires_in_minutes=ceil(ttl / 60),
        )

        return SendRegistrationCodeResult(
            flow_token=flow_token,
            expires_in_seconds=ttl,
        )

    def verify_registration_code(
        self,
        *,
        email: str,
        code: str,
        flow_token: str,
    ) -> None:
        """
        核對驗證碼，成功後保存驗證時間。

        flow_token 之後由 router 從 HttpOnly Cookie 取得，
        不新增到前端約定的 JSON 欄位中。
        """

        # 這個方法不加 @Transactional()。
        # 驗證碼錯誤時，仍需要提交 failed_attempts，
        # 不能因為拋出錯誤就把計數回滾。
        pending_error: InvalidVerificationCodeError | None = None

        try:
            secret = self.settings.auth_code_secret.get_secret_value()
            if not secret:
                raise ValueError("尚未設定 AUTH_CODE_SECRET")

            record = self.verifications.get_by_email(
                email.lower(),
                for_update=True,
            )

            # 找不到紀錄或缺少流程憑證，統一視為驗證不符。
            if record is None or not flow_token:
                raise InvalidVerificationCodeError("驗證資料不正確")

            if not hmac.compare_digest(
                record.flow_token_hash,
                hash_token(flow_token),
            ):
                raise InvalidVerificationCodeError("驗證資料不正確")

            if record.consumed_at is not None:
                raise RegistrationNotVerifiedError("驗證資格已使用")

            now = datetime.now(timezone.utc)

            if record.expires_at <= now:
                raise VerificationCodeExpiredError(
                    "驗證碼已過期，請重新取得驗證碼"
                )

            if record.failed_attempts >= self.settings.auth_code_max_attempts:
                raise VerificationAttemptsExceededError(
                    "驗證錯誤次數已達上限，請重新取得驗證碼"
                )

            matches = verify_verification_code(
                email=record.email,
                code=code,
                stored_hash=record.code_hash,
                secret_key=secret,
            )

            if not matches:
                record.failed_attempts += 1

                # 先準備錯誤，等失敗次數成功保存後再拋出。
                pending_error = InvalidVerificationCodeError(
                    "驗證碼不正確，請重新輸入"
                )
            elif record.verified_at is None:
                # 重複提交正確驗證碼時，保留第一次成功時間。
                record.verified_at = now

            self.uow.commit()

        except Exception:
            # 查詢或提交失敗時撤回資料庫變更。
            self.uow.rollback()
            raise

        # 刻意放在 try/except 外面：
        # 這是資料已成功提交後的業務錯誤，不應再回滾。
        if pending_error is not None:
            raise pending_error

    @Transactional()
    def register(
        self,
        *,
        nickname: str,
        email: str,
        password: str,
        flow_token: str,
        is_landlord: bool = False,
    ) -> None:
        """
        使用已通過的 Email 驗證資格建立會員。

        nickname、email、password 的格式，
        由 router 的 RegisterRequest 先行驗證。

        新增會員與消耗驗證資格，必須在同一交易內完成。
        """

        email = email.lower()

        # 與驗證、重寄使用相同紀錄的資料列鎖，
        # 避免同一份資格被同時使用。
        record = self.verifications.get_by_email(
            email,
            for_update=True,
        )

        if record is None or not flow_token:
            raise RegistrationNotVerifiedError(
                "請先完成 Email 驗證"
            )

        if not hmac.compare_digest(
            record.flow_token_hash,
            hash_token(flow_token),
        ):
            raise RegistrationNotVerifiedError(
                "註冊流程不符，請重新驗證 Email"
            )

        if record.consumed_at is not None:
            raise RegistrationNotVerifiedError(
                "驗證資格已使用，請重新開始註冊"
            )

        if record.verified_at is None:
            raise RegistrationNotVerifiedError(
                "請先完成 Email 驗證"
            )

        now = datetime.now(timezone.utc)

        # 目前設計：完成註冊也必須在本次驗證碼效期內。
        # 驗證成功不會另外延長資格。
        if record.expires_at <= now:
            raise RegistrationNotVerifiedError(
                "驗證資格已過期，請重新取得驗證碼"
            )

        if record.failed_attempts >= self.settings.auth_code_max_attempts:
            raise RegistrationNotVerifiedError(
                "驗證資格已失效，請重新取得驗證碼"
            )

        # 先提供可理解的錯誤；
        # 資料庫的唯一索引仍是防止重複帳號的最後防線。
        if self.users.get_by_email(email) is not None:
            raise EmailAlreadyRegisteredError(
                "此電子郵件已被使用"
            )

        user = User(
            email=email,
            user_name=nickname,
            is_landlord=is_landlord,
            password_hash=hash_password(password),
            password_algo="argon2id",
            status="A",
            failed_attempts=0,
            email_verified_at=record.verified_at,
            password_changed_at=now,
        )

        self.users.add(user)

        # 標記資格已使用，不能再次拿它建立帳號。
        record.consumed_at = now

        # 不在此處自行 commit。
        # 方法正常結束後，由 @Transactional() 統一提交。
    def login(
        self,
        *,
        email: str,
        password: str,
        remember_me: bool,
        user_agent: str | None = None,
    ) -> LoginResult:
        """核對帳密，保存失敗次數或建立登入紀錄。"""

        pending_error: InvalidCredentialsError | None = None
        result: LoginResult | None = None

        try:
            user = self.users.get_by_email(
                email.lower(),
                for_update=True,
                )
            now = datetime.now(timezone.utc)

            if user is None:
                raise InvalidCredentialsError("電子郵件或密碼不正確")

            if user.status == "I":
                raise AccountUnavailableError("帳號目前無法登入")

            if user.status == "L":
                if user.locked_until is None or user.locked_until > now:
                    raise AccountUnavailableError(
                        "帳號暫時鎖定，請稍後再試"
                    )

                # 鎖定到期後，恢復登入嘗試。
                user.status = "A"
                user.locked_until = None
                user.failed_attempts = 0

            if not verify_password(password, user.password_hash):
                user.failed_attempts += 1

                if user.failed_attempts >= self.settings.auth_login_max_attempts:
                    user.status = "L"
                    user.locked_until = now + timedelta(
                        seconds=self.settings.auth_login_lock_seconds
                    )

                pending_error = InvalidCredentialsError(
                    "電子郵件或密碼不正確"
                )
            else:
                user.failed_attempts = 0
                user.locked_until = None
                user.status = "A"
                user.last_login_at = now

                ttl = (
                    self.settings.auth_remember_ttl_seconds
                    if remember_me
                    else self.settings.auth_session_ttl_seconds
                )

                token = generate_token()

                # 資料庫只保存 token 的雜湊。
                self.sessions.add(
                    UserSession(
                        user_id=user.user_id,
                        token_hash=hash_token(token),
                        user_agent=user_agent,
                        expires_at=now + timedelta(seconds=ttl),
                    )
                )

                result = LoginResult(
                    user_id=user.user_id,
                    nickname=user.user_name,
                    email=user.email,
                    is_landlord=bool(user.is_landlord),
                    expires_in_seconds=ttl,
                    session_token=token,
                )

            self.uow.commit()

        except Exception:
            self.uow.rollback()
            raise

        # 失敗計數提交成功後，才回報密碼錯誤。
        # 因此這個方法不加 @Transactional()。
        if pending_error is not None:
            raise pending_error

        if result is None:
            raise RuntimeError("登入流程未產生結果")

        return result

    def get_current_user(self, session_token: str) -> CurrentUserResult:
        """依 Cookie 憑證查詢有效登入紀錄與會員狀態。"""

        if not session_token:
            raise NotAuthenticatedError("請先登入")

        # Cookie 保存原始 token，資料庫只保存雜湊。
        session = self.sessions.get_active_by_token_hash(
            hash_token(session_token)
        )

        # repository 已檢查尚未過期且未撤銷。
        if session is None:
            raise NotAuthenticatedError("登入已失效，請重新登入")

        user = self.users.get_by_id(session.user_id)

        # 停用或鎖定的會員不能繼續使用原本的登入資格。
        if user is None or user.status != "A":
            raise NotAuthenticatedError("登入已失效，請重新登入")

        return CurrentUserResult(
            user_id=user.user_id,
            nickname=user.user_name,
            email=user.email,
            is_landlord=bool(user.is_landlord),
        )
    @Transactional()
    def logout(self, session_token: str) -> None:
        """
        撤銷目前裝置的登入紀錄。

        沒有憑證或紀錄已失效時，也視為登出完成。
        不影響同一會員在其他裝置的登入。
        """

        if not session_token:
            return

        session = self.sessions.get_active_by_token_hash(
            hash_token(session_token)
        )

        if session is not None:
            session.revoked_at = datetime.now(timezone.utc)

        # 由 @Transactional() 提交變更；
        # 發生資料庫錯誤則回滾。

    @Transactional()
    def forgot_password(self, *, email: str) -> None:
        """
        帳號存在時，建立一次性憑證並寄出重設連結。

        不回傳會員是否存在，也不回傳 token。
        API 的統一成功訊息稍後由 router 處理。
        """

        user = self.users.get_by_email(email.lower())

        # 帳號不存在就結束，不寄信。
        # router 仍會回傳與帳號存在時相同的訊息。
        if user is None:
            return

        # 僅使用後端設定的頁面網址，不採用前端傳入的網址。
        page = urlsplit(self.settings.auth_reset_page_url)

        if page.scheme not in ("http", "https") or not page.netloc:
            raise ValueError("重設密碼頁網址設定不正確")

        token = generate_token()
        now = datetime.now(timezone.utc)
        ttl = self.settings.auth_reset_ttl_seconds

        # 原始 token 只出現在信件連結；
        # 資料庫只保存它的雜湊。
        self.password_resets.add(
            PasswordResetToken(
                user_id=user.user_id,
                token_hash=hash_token(token),
                expires_at=now + timedelta(seconds=ttl),
            )
        )

        # 保留設定網址原有的查詢參數，
        # 並移除可能存在的舊 token，確保只放入本次的新 token。
        query = [
            (key, value)
            for key, value in parse_qsl(
                page.query,
                keep_blank_values=True,
            )
            if key != "token"
        ]
        query.append(("token", token))

        reset_url = urlunsplit(
            (
                page.scheme,
                page.netloc,
                page.path,
                urlencode(query),
                "",  # 不使用網址 fragment。
            )
        )

        self.mail_sender.send_password_reset(
            email=user.email,
            reset_url=reset_url,
            expires_in_minutes=ceil(ttl / 60),
        )

        # 正常結束後，由 @Transactional() 提交。
        # 寄信失敗時拋出例外，資料庫變更會回滾。

    @Transactional()
    def reset_password(
        self,
        *,
        token: str,
        new_password: str,
    ) -> None:
        """
        使用一次性憑證更新密碼。

        新密碼格式與確認密碼，由 ResetPasswordRequest 驗證。
        此處負責驗證 token 與更新資料。
        """

        if not token:
            raise InvalidPasswordResetTokenError(
                "重設連結無效或已過期，請重新申請"
            )

        # 鎖定憑證紀錄，避免同一 token 同時使用兩次。
        record = self.password_resets.get_by_token_hash(
            hash_token(token),
            for_update=True,
        )

        now = datetime.now(timezone.utc)

        if (
            record is None
            or record.used_at is not None
            or record.expires_at <= now
        ):
            raise InvalidPasswordResetTokenError(
                "重設連結無效或已過期，請重新申請"
            )

        user = self.users.get_by_id(
            record.user_id,
            for_update=True,
        )

        if user is None:
            raise InvalidPasswordResetTokenError(
                "重設連結無效或已過期，請重新申請"
            )

        # 等待會員鎖期間，重設憑證也可能剛好到期。
        now = datetime.now(timezone.utc)

        if record.expires_at <= now:
            raise InvalidPasswordResetTokenError(
                "重設連結無效或已過期，請重新申請"
            )

        # 下方原本更新密碼、消耗 token、撤銷 session 的程式保留。

        # 只保存新密碼的雜湊，不保存原始密碼。
        user.password_hash = hash_password(new_password)
        user.password_algo = "argon2id"
        user.password_changed_at = now

        # 使用過的憑證不能再次重設密碼。
        record.used_at = now

        # 舊裝置的登入紀錄全部撤銷，使用者需要重新登入。
        self.sessions.revoke_all_for_user(user.user_id)

        # 方法成功結束後，由 @Transactional() 統一提交。
        # 任何步驟失敗則回滾，不留下只完成一半的更新。
