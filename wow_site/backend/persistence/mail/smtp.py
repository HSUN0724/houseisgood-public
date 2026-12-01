"""透過 SMTP 寄送註冊驗證碼與重設密碼連結。"""

import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr

from backend.config.settings import Settings
from backend.persistence.mail.base import MailDeliveryError


class SmtpMailSender:
    """實作 MailSender 約定的兩種寄信方法。"""

    def __init__(self, settings: Settings) -> None:
        # 由外部傳入設定，方便之後組裝與測試。
        self.settings = settings

    def send(self, *, email: str, subject: str, body: str) -> None:
        """寄一封純文字信；會員通知與批次任務告警共用這個流程。"""

        if not self.settings.smtp_host:
            raise MailDeliveryError("尚未設定 SMTP_HOST")

        if not self.settings.smtp_from_email:
            raise MailDeliveryError("尚未設定 SMTP_FROM_EMAIL")

        try:
            # 使用標準函式庫組成信件，避免手動拼接郵件標頭。
            message = EmailMessage()
            message["From"] = formataddr(
                (
                    self.settings.smtp_from_name,
                    self.settings.smtp_from_email,
                )
            )
            message["To"] = email
            message["Subject"] = subject
            message.set_content(body)

            with smtplib.SMTP(
                host=self.settings.smtp_host,
                port=self.settings.smtp_port,
                timeout=self.settings.smtp_timeout_seconds,
            ) as client:
                if self.settings.smtp_starttls:
                    # 使用系統信任的憑證驗證郵件伺服器。
                    # 若加密連線失敗，就停止，不退回明文寄送。
                    client.starttls(context=ssl.create_default_context())

                if self.settings.smtp_username:
                    # 設有帳號時才登入，支援不需帳密的本機測試伺服器。
                    client.login(
                        self.settings.smtp_username,
                        self.settings.smtp_password.get_secret_value(),
                    )

                client.send_message(message)

        except (smtplib.SMTPException, OSError, ValueError) as exc:
            # 對上層提供統一錯誤；不要把帳密或信件內容回傳給前端。
            raise MailDeliveryError("郵件寄送失敗") from exc

    def send_registration_code(
        self,
        *,
        email: str,
        code: str,
        expires_in_minutes: int,
    ) -> None:
        """寄送六位數註冊驗證碼。"""

        body = (
            "您好：\n\n"
            f"您的 WOW 挖屋註冊驗證碼是：{code}\n\n"
            f"驗證碼將於 {expires_in_minutes} 分鐘後失效。\n"
            "請勿將驗證碼提供給他人。\n"
            "若非您本人操作，請忽略此信件。\n"
        )

        self.send(
            email=email,
            subject="【WOW 挖屋】註冊驗證碼",
            body=body,
        )

    def send_password_reset(
        self,
        *,
        email: str,
        reset_url: str,
        expires_in_minutes: int,
    ) -> None:
        """寄送一次性重設密碼連結。"""

        body = (
            "您好：\n\n"
            "請透過以下連結重設 WOW 挖屋密碼：\n"
            f"{reset_url}\n\n"
            f"連結將於 {expires_in_minutes} 分鐘後失效，且只能使用一次。\n"
            "請勿將連結提供給他人。\n"
            "若非您本人操作，請忽略此信件。\n"
        )

        self.send(
            email=email,
            subject="【WOW 挖屋】重設密碼",
            body=body,
        )