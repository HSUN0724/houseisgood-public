"""管理後台的角色與權限對照。

程式**只檢查權限**，不直接比對角色名稱；要調整「哪個角色能做什麼」時只改
`ROLE_PERMISSIONS`，不必動 router。新增權限的步驟：

1. 在 :class:`Perm` 加一個值；
2. 更新 :data:`ROLE_PERMISSIONS`；
3. 更新 `tests/test_admin_permissions.py`（對照表每一格都有測試）。

新增**角色**還要改 `wow.admin_users.role` 的 CHECK constraint，需另寫 migration。
"""

from __future__ import annotations

from enum import StrEnum


class Role(StrEnum):
    """管理員角色。"""

    SUPER_ADMIN = "super_admin"
    OPERATOR = "operator"
    REVIEWER = "reviewer"


class Perm(StrEnum):
    """可授權的操作。值同時用於 API 回應與前端選單過濾。"""

    DASHBOARD_VIEW = "dashboard:view"

    JOB_VIEW = "job:view"
    JOB_RUN = "job:run"

    LANDLORD_VIEW = "landlord:view"
    LANDLORD_REVIEW = "landlord:review"
    LANDLORD_PII = "landlord:pii"

    PROMO_MANAGE = "promo:manage"

    ADMIN_MANAGE = "admin:manage"
    AUDIT_VIEW = "audit:view"


ROLE_PERMISSIONS: dict[Role, frozenset[Perm]] = {
    # 全部權限。
    Role.SUPER_ADMIN: frozenset(Perm),
    # 資料維運：看得到儀表板與任務，也能執行批次與維護搜尋頁輪播；碰不到房東個資與帳號。
    Role.OPERATOR: frozenset(
        {
            Perm.DASHBOARD_VIEW,
            Perm.JOB_VIEW,
            Perm.JOB_RUN,
            Perm.PROMO_MANAGE,
        }
    ),
    # 房東資料審核：需要看聯絡資訊才審得下去。
    Role.REVIEWER: frozenset(
        {
            Perm.DASHBOARD_VIEW,
            Perm.JOB_VIEW,
            Perm.LANDLORD_VIEW,
            Perm.LANDLORD_REVIEW,
            Perm.LANDLORD_PII,
        }
    ),
}


def parse_role(value: str) -> Role | None:
    """把資料庫或 CLI 的字串轉成角色；不認得時回傳 None。"""

    try:
        return Role(value)
    except ValueError:
        return None


def permissions_for(role: Role) -> frozenset[Perm]:
    """取得角色對應的權限集合。"""

    return ROLE_PERMISSIONS[role]


def role_label(role: Role) -> str:
    """畫面上顯示的角色名稱。"""

    return {
        Role.SUPER_ADMIN: "超級管理員",
        Role.OPERATOR: "營運人員",
        Role.REVIEWER: "審核人員",
    }[role]
