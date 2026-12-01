"""會員資料存取，不負責密碼核對或登入規則。"""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.models.user import User


class UserRepository:
    """使用 SQLAlchemy 操作 wow.users。"""

    def __init__(self, session: Session) -> None:
        # 由外部注入 Session，與其他 repository 共用同一次交易。
        self.session = session

    def get_by_email(
        self,
        email: str,
        *,
        for_update: bool = False,
    ) -> User | None:
        """不分大小寫查詢 Email，需要時鎖定會員資料列。"""

        stmt = select(User).where(
            func.lower(User.email) == email.lower()
        )

        if for_update:
            # 同一會員的登入請求依序更新失敗次數。
            # 鎖定在交易提交或回滾時釋放。
            stmt = stmt.with_for_update()

        return self.session.scalar(stmt)

    def get_by_id(
        self,
        user_id: int,
        *,
        for_update: bool = False,
    ) -> User | None:
        """依會員編號查詢，需要時鎖定資料列。"""

        stmt = select(User).where(User.user_id == user_id)

        if for_update:
            stmt = stmt.with_for_update()

        return self.session.scalar(stmt)

    def add(self, user: User) -> None:
        """加入新會員，但不在這裡提交交易。"""

        self.session.add(user)