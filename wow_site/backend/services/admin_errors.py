"""管理後台的業務錯誤。

與會員的 `auth_errors` 分開，避免兩種登入流程的錯誤處理互相牽連。
這裡不設定 HTTP 狀態碼，router 負責轉換。
"""


class AdminError(Exception):
    """管理後台業務錯誤的共同父類別。"""


class InvalidAdminCredentialsError(AdminError):
    """帳號不存在、密碼錯誤或帳號不可用。

    對外一律使用相同訊息，不透露是哪一項。
    """


class AdminNotAuthenticatedError(AdminError):
    """缺少登入憑證，或登入紀錄過期、撤銷、閒置過久。"""


class AdminPermissionDeniedError(AdminError):
    """已登入，但角色沒有這項權限。"""


class AdminAccountExistsError(AdminError):
    """Email 已被其他管理員使用。"""


class AdminNotFoundError(AdminError):
    """找不到指定的管理員帳號。"""


class LastSuperAdminError(AdminError):
    """不可降級或停用最後一位啟用中的 super_admin。"""


class WeakAdminPasswordError(AdminError):
    """密碼長度不足，或新密碼與目前相同。"""


class WrongAdminPasswordError(AdminError):
    """變更密碼時提供的「目前密碼」不正確。"""
