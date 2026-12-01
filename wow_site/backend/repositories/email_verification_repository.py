"""Email 驗證資料存取，只負責查詢與寫入，不處理寄信規則。"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.user import EmailVerification


class EmailVerificationRepository:
    """使用 SQLAlchemy 操作 Email 驗證資料。"""

    def __init__(self, session: Session) -> None:
        # 接收外部提供的資料庫 Session。
        # 不自行建立連線，也不在這裡提交交易。
        self.session = session

    def get_by_email(
        self,
        email: str,
        *,
        for_update: bool = False,
    ) -> EmailVerification | None:
        """依 Email 查詢驗證紀錄，找不到則回傳 None。"""

        # 建立查詢條件，此時尚未執行 SQL。
        stmt = select(EmailVerification).where(
            EmailVerification.email == email.lower()
        )

        if for_update:
            # PostgreSQL 會鎖定查到的資料列，
            # 直到這次交易提交或回滾。
            stmt = stmt.with_for_update()

        # 執行查詢，回傳第一筆模型物件；沒有資料則回傳 None。
        return self.session.scalar(stmt)

    def add(self, verification: EmailVerification) -> None:
        """將新的驗證紀錄加入目前的資料庫 Session。"""

        # add() 先讓 Session 追蹤這個物件。
        # 實際 INSERT 在 flush 時發生，commit 前也會自動 flush。
        self.session.add(verification)