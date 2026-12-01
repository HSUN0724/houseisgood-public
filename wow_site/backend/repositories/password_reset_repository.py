"""重設密碼憑證的資料存取。"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.user import PasswordResetToken


class PasswordResetRepository:
    """操作 wow.password_reset_tokens，不處理密碼更新規則。"""

    def __init__(self, session: Session) -> None:
        # 與會員、登入紀錄 repository 共用同一次交易。
        self.session = session

    def add(self, token: PasswordResetToken) -> None:
        """加入憑證，交易交由 service 提交。"""
        self.session.add(token)

    def get_by_token_hash(
        self,
        token_hash: str,
        *,
        for_update: bool = False,
    ) -> PasswordResetToken | None:
        """查詢憑證紀錄，找不到則回傳 None。"""

        stmt = select(PasswordResetToken).where(
            PasswordResetToken.token_hash == token_hash
        )

        if for_update:
            # 讓同一個 token 的並行使用依序進行。
            # 後取得鎖的請求必須重新檢查 used_at。
            stmt = stmt.with_for_update()

        return self.session.scalar(stmt)