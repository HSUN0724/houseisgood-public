"""任務失敗通知的收件人：`wow.admin_job_notification`。

每個任務各自一份清單；任務刪除時由外鍵 `ON DELETE CASCADE` 一併移除。
"""

from __future__ import annotations

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from backend.models.admin_job import AdminJobNotification


class AdminJobNotificationRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_all(self) -> list[AdminJobNotification]:
        return list(
            self.session.scalars(
                select(AdminJobNotification).order_by(
                    AdminJobNotification.job_key, AdminJobNotification.email
                )
            )
        )

    def list_for_job(self, job_key: int) -> list[AdminJobNotification]:
        return list(
            self.session.scalars(
                select(AdminJobNotification)
                .where(AdminJobNotification.job_key == job_key)
                .order_by(AdminJobNotification.email)
            )
        )

    def enabled_emails(self, job_key: int) -> list[str]:
        """worker 寄信用：這個任務所有啟用中的收件人。"""

        return list(
            self.session.scalars(
                select(AdminJobNotification.email)
                .where(
                    AdminJobNotification.job_key == job_key,
                    AdminJobNotification.enabled.is_(True),
                )
                .order_by(AdminJobNotification.email)
            )
        )

    def add(self, *, job_key: int, email: str, created_by: int | None) -> bool:
        """新增收件人；同一個任務已經有這個 email 時回 `False`。"""

        stmt = (
            pg_insert(AdminJobNotification)
            .values(job_key=job_key, email=email, created_by=created_by)
            .on_conflict_do_nothing()
            .returning(AdminJobNotification.email)
        )
        return self.session.execute(stmt).scalar_one_or_none() is not None

    def set_enabled(self, *, job_key: int, email: str, enabled: bool) -> bool:
        result = self.session.execute(
            update(AdminJobNotification)
            .where(
                AdminJobNotification.job_key == job_key,
                AdminJobNotification.email == email,
            )
            .values(enabled=enabled)
        )
        return bool(result.rowcount)

    def delete(self, *, job_key: int, email: str) -> bool:
        result = self.session.execute(
            delete(AdminJobNotification).where(
                AdminJobNotification.job_key == job_key,
                AdminJobNotification.email == email,
            )
        )
        return bool(result.rowcount)
