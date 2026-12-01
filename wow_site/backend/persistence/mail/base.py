"""寄信介面，讓會員流程不必直接依賴 SMTP 實作。"""

from typing import Protocol


class MailDeliveryError(RuntimeError):
    """
    寄信失敗時使用的錯誤。

    之後 SMTP 實作會將連線、驗證或寄送錯誤轉成這個類型，
    讓 service 不必認識郵件套件的各種例外。
    """


class MailSender(Protocol):
    """
    約定會員系統需要的寄信功能。

    正式執行時使用 SMTP 實作；
    測試時可以替換成不對外寄信的測試物件。
    """

    def send_registration_code(
        self,
        *,
        email: str,
        code: str,
        expires_in_minutes: int,
    ) -> None:
        """
        寄送六位數註冊驗證碼。

        email：收件人。
        code：本次產生的原始驗證碼，僅用於寄信。
        expires_in_minutes：告知收件人驗證碼多久後失效。
        """
        ...

    def send_password_reset(
        self,
        *,
        email: str,
        reset_url: str,
        expires_in_minutes: int,
    ) -> None:
        """
        寄送一次性重設密碼連結。

        reset_url：由後端依可信任的前端網址設定組成，
        不直接採用使用者傳入的網址。
        """
        ...
    def send(self, *, email: str, subject: str, body: str) -> None:
        """寄一封純文字信（批次任務告警用）。

        與上面的會員通知分開宣告，是因為它們的內容與收件人來源不同；
        實作可以共用同一個寄信流程。
        """
        ...
