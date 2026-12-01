"""稽核紀錄的查詢。

只讀；不提供刪除（稽核的價值就在於留得住）。
"""

from __future__ import annotations

from datetime import datetime

from backend.repositories.admin_repository import (
    AdminAuditRepository,
    AdminUserRepository,
)
from backend.schemas.admin_audit import AdminAuditEntry, AdminAuditPage

#: 每次登入都會寫一筆，預設不顯示（需要的話用篩選打開）。
NOISY_ACTIONS = ("admin.login.success",)

DEFAULT_PER_PAGE = 50
MAX_PER_PAGE = 200


class AdminAuditService:
    """把 `wow.admin_audit_log` 整理成畫面要的形狀。"""

    def __init__(
        self,
        audits: AdminAuditRepository,
        admins: AdminUserRepository,
    ) -> None:
        self.audits = audits
        self.admins = admins

    def list_entries(
        self,
        *,
        action: str | None = None,
        admin_id: int | None = None,
        created_from: datetime | None = None,
        created_to: datetime | None = None,
        include_login_success: bool = False,
        page: int = 1,
        per_page: int = DEFAULT_PER_PAGE,
    ) -> AdminAuditPage:
        """列出稽核紀錄。

        `include_login_success=false` 時會濾掉 `admin.login.success`：它每次
        登入都寫一筆，不濾的話最近紀錄幾乎都是它。
        """

        page = max(page, 1)
        per_page = min(max(per_page, 1), MAX_PER_PAGE)
        exclude = () if include_login_success else NOISY_ACTIONS

        rows = self.audits.list_entries(
            action=action,
            admin_id=admin_id,
            created_from=created_from,
            created_to=created_to,
            exclude_actions=exclude,
            limit=per_page,
            offset=(page - 1) * per_page,
        )
        total = self.audits.count_entries(
            action=action,
            admin_id=admin_id,
            created_from=created_from,
            created_to=created_to,
            exclude_actions=exclude,
        )

        # 管理員人數很少，直接載進來對照，不必為此寫 join。
        emails = {row.admin_id: row.email for row in self.admins.list_all()}

        return AdminAuditPage(
            entries=[
                AdminAuditEntry(
                    id=row.audit_id,
                    action=row.action,
                    admin_id=row.admin_id,
                    admin_email=emails.get(row.admin_id) if row.admin_id else None,
                    target_type=row.target_type,
                    target_id=row.target_id,
                    detail=row.detail or {},
                    ip=row.ip,
                    created_at=row.created_at,
                )
                for row in rows
            ],
            total=total,
            page=page,
            per_page=per_page,
            pages=max(1, -(-total // per_page)),
        )
