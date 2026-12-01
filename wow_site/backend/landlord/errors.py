"""房東功能的錯誤型別與功能開關檢查。

`LandlordError` 仍由 `backend.services.landlord_service` 重新匯出，
讓既有呼叫端與測試不需同步改 import。
"""

from backend.config.settings import settings


class LandlordError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def require_landlord_enabled():
    if not settings.landlord_enabled:
        raise LandlordError("房東功能尚未開放；請先確認隔離測試環境，未執行任何寫入。", 503)
