"""登入紀錄的資料存取，對應 wow.sessions。"""

from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from backend.models.user import UserSession


class SessionRepository:
    """操作登入紀錄，不負責核對會員密碼。"""

    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, session: UserSession) -> None:
        """加入登入紀錄，交易由 service 提交。"""
        self.session.add(session)

    def get_active_by_token_hash(
        self,
        token_hash: str,
    ) -> UserSession | None:
        """依文件，只接受未撤銷且尚未過期的 session。"""

        now = datetime.now(timezone.utc)

        stmt = select(UserSession).where(
            UserSession.token_hash == token_hash,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
        )

        return self.session.scalar(stmt)

    def revoke_all_for_user(self, user_id: int) -> None:
        """將會員尚未撤銷的登入紀錄標記為已撤銷。"""

        now = datetime.now(timezone.utc)

        stmt = (
            update(UserSession)
            .where(
                UserSession.user_id == user_id,
                UserSession.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )

        # 執行更新，但不提交，讓 service 統一管理交易。
        self.session.execute(stmt)