"""會員流程的業務錯誤，不在這裡設定 HTTP 狀態碼。"""


class AuthError(Exception):
    """會員業務錯誤的共同父類別。"""


class EmailAlreadyRegisteredError(AuthError):
    """Email 已被會員帳號使用。"""


class VerificationResendTooSoonError(AuthError):
    """距離上次寄送尚未滿重寄間隔。"""

    def __init__(self, retry_after_seconds: int) -> None:
        # 保存還需要等待多久，供 router 回傳重試資訊。
        self.retry_after_seconds = retry_after_seconds
        super().__init__("請稍後再重新寄送驗證碼")


class InvalidVerificationCodeError(AuthError):
    """驗證碼錯誤，或找不到符合的驗證流程。"""


class VerificationCodeExpiredError(AuthError):
    """驗證碼已超過有效期限。"""


class VerificationAttemptsExceededError(AuthError):
    """錯誤次數已達上限，需要重新取得驗證碼。"""


class RegistrationNotVerifiedError(AuthError):
    """尚未取得有效的 Email 驗證資格，或資格已使用。"""

class InvalidCredentialsError(AuthError):
    """
    帳號不存在或密碼錯誤。

    統一回應，不向前端透露是哪一項錯誤。
    """

class AccountUnavailableError(AuthError):
    """帳號停用或仍在鎖定期間，暫時不允許登入。"""

class NotAuthenticatedError(AuthError):
    """缺少登入憑證，或登入紀錄已過期、撤銷。"""

class InvalidPasswordResetTokenError(AuthError):
    """
    重設密碼憑證不存在、已過期或已使用。

    對外統一提示重新申請，不揭露具體的憑證狀態。
    """