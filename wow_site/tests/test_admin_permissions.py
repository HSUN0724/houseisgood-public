"""角色與權限對照表的測試。

對照表每一格都測，改動 `ROLE_PERMISSIONS` 卻沒更新這裡時會直接失敗——
權限變更一定是刻意的。
"""

import pytest

from backend.security.admin_permissions import (
    Perm,
    Role,
    parse_role,
    permissions_for,
    role_label,
)

# (角色, 權限, 是否允許)；刻意逐一列出，而不是用集合推導。
EXPECTED = [
    # super_admin：全部允許。
    (Role.SUPER_ADMIN, Perm.DASHBOARD_VIEW, True),
    (Role.SUPER_ADMIN, Perm.JOB_VIEW, True),
    (Role.SUPER_ADMIN, Perm.JOB_RUN, True),
    (Role.SUPER_ADMIN, Perm.LANDLORD_VIEW, True),
    (Role.SUPER_ADMIN, Perm.LANDLORD_REVIEW, True),
    (Role.SUPER_ADMIN, Perm.LANDLORD_PII, True),
    (Role.SUPER_ADMIN, Perm.PROMO_MANAGE, True),
    (Role.SUPER_ADMIN, Perm.ADMIN_MANAGE, True),
    (Role.SUPER_ADMIN, Perm.AUDIT_VIEW, True),
    # operator：資料維運，碰不到個資與帳號。
    (Role.OPERATOR, Perm.DASHBOARD_VIEW, True),
    (Role.OPERATOR, Perm.JOB_VIEW, True),
    (Role.OPERATOR, Perm.JOB_RUN, True),
    (Role.OPERATOR, Perm.LANDLORD_VIEW, False),
    (Role.OPERATOR, Perm.LANDLORD_REVIEW, False),
    (Role.OPERATOR, Perm.LANDLORD_PII, False),
    (Role.OPERATOR, Perm.PROMO_MANAGE, True),
    (Role.OPERATOR, Perm.ADMIN_MANAGE, False),
    (Role.OPERATOR, Perm.AUDIT_VIEW, False),
    # reviewer：房東審核，不能執行批次或管帳號。
    (Role.REVIEWER, Perm.DASHBOARD_VIEW, True),
    (Role.REVIEWER, Perm.JOB_VIEW, True),
    (Role.REVIEWER, Perm.JOB_RUN, False),
    (Role.REVIEWER, Perm.LANDLORD_VIEW, True),
    (Role.REVIEWER, Perm.LANDLORD_REVIEW, True),
    (Role.REVIEWER, Perm.LANDLORD_PII, True),
    (Role.REVIEWER, Perm.PROMO_MANAGE, False),
    (Role.REVIEWER, Perm.ADMIN_MANAGE, False),
    (Role.REVIEWER, Perm.AUDIT_VIEW, False),
]


@pytest.mark.parametrize(("role", "permission", "allowed"), EXPECTED)
def test_role_permission_matrix(role: Role, permission: Perm, allowed: bool) -> None:
    assert (permission in permissions_for(role)) is allowed


def test_every_role_has_permissions() -> None:
    """每個角色都要有定義，不能漏掉。"""

    for role in Role:
        assert permissions_for(role), f"{role.value} 沒有定義任何權限"


def test_super_admin_has_every_permission() -> None:
    """新增權限時，super_admin 應自動包含它。"""

    assert permissions_for(Role.SUPER_ADMIN) == frozenset(Perm)


def test_parse_role_rejects_unknown_values() -> None:
    assert parse_role("reviewer") is Role.REVIEWER
    # 大小寫不同、空字串、亂填都視為不認得。
    assert parse_role("Reviewer") is None
    assert parse_role("") is None
    assert parse_role("root") is None


def test_role_labels_are_chinese() -> None:
    assert role_label(Role.SUPER_ADMIN) == "超級管理員"
    assert role_label(Role.OPERATOR) == "營運人員"
    assert role_label(Role.REVIEWER) == "審核人員"
