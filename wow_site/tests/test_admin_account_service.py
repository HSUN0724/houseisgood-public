"""管理員帳號維護流程的測試（不連資料庫）。"""

import pytest

from backend.config.settings import Settings
from backend.security.admin_permissions import Role
from backend.security.passwords import verify_password
from backend.services.admin_account_service import (
    AdminAccountService,
    role_from_text,
)
from backend.services.admin_errors import (
    AdminAccountExistsError,
    AdminNotFoundError,
    LastSuperAdminError,
    WeakAdminPasswordError,
)
from tests.admin_fakes import (
    FakeAdminRepository,
    FakeAuditRepository,
    FakeSessionRepository,
    FakeUnitOfWork,
    make_admin,
)

GOOD_PASSWORD = "a-very-long-admin-password"


def make_service(admins: list | None = None):
    repository = FakeAdminRepository(admins or [])
    sessions = FakeSessionRepository()
    audits = FakeAuditRepository()
    uow = FakeUnitOfWork()
    service = AdminAccountService(
        repository, sessions, audits, uow, Settings()
    )
    return service, repository, sessions, audits, uow


def test_create_normalizes_email_and_hashes_password():
    service, repository, _, audits, _ = make_service()

    admin = service.create(
        email="Ops@WOW.idv.tw",
        display_name="營運",
        password=GOOD_PASSWORD,
        role=Role.OPERATOR,
    )

    assert admin.email == "ops@wow.idv.tw"
    assert admin.role == "operator"
    assert admin.status == "A"
    assert admin.password_hash != GOOD_PASSWORD
    assert verify_password(GOOD_PASSWORD, admin.password_hash)
    assert repository.rows == [admin]
    assert audits.actions() == ["admin.account.create"]
    # 稽核不含密碼。
    assert GOOD_PASSWORD not in str(audits.details())


def test_create_rejects_duplicate_email_ignoring_case():
    service, _, _, _, _ = make_service([make_admin(email="ops@wow.idv.tw")])

    with pytest.raises(AdminAccountExistsError):
        service.create(
            email="OPS@wow.idv.tw",
            display_name="重複",
            password=GOOD_PASSWORD,
            role=Role.REVIEWER,
        )


def test_create_rejects_weak_password_and_bad_email():
    service, _, _, _, _ = make_service()

    with pytest.raises(WeakAdminPasswordError):
        service.create(
            email="a@wow.idv.tw",
            display_name="短",
            password="short",
            role=Role.REVIEWER,
        )

    with pytest.raises(ValueError):
        service.create(
            email="not-an-email",
            display_name="壞",
            password=GOOD_PASSWORD,
            role=Role.REVIEWER,
        )

    with pytest.raises(ValueError):
        service.create(
            email="b@wow.idv.tw",
            display_name="   ",
            password=GOOD_PASSWORD,
            role=Role.REVIEWER,
        )


def test_set_role_revokes_sessions_and_audits():
    admin = make_admin(role="reviewer")
    service, _, sessions, audits, _ = make_service([admin])
    from datetime import datetime, timezone

    from backend.models.admin import AdminSession

    sessions.add(
        AdminSession(
            admin_id=admin.admin_id,
            token_hash="x" * 64,
            last_seen_at=datetime.now(timezone.utc),
            expires_at=datetime.now(timezone.utc),
        )
    )

    service.set_role(email=admin.email, role=Role.OPERATOR)

    assert admin.role == "operator"
    assert all(row.revoked_at is not None for row in sessions.rows)
    assert audits.actions() == ["admin.account.role_change"]
    assert audits.details()[0]["from"] == "reviewer"
    assert audits.details()[0]["to"] == "operator"


def test_cannot_remove_last_active_super_admin():
    only_super = make_admin(role="super_admin")
    service, _, _, _, _ = make_service([only_super])

    with pytest.raises(LastSuperAdminError):
        service.set_role(email=only_super.email, role=Role.REVIEWER)

    with pytest.raises(LastSuperAdminError):
        service.set_status(email=only_super.email, enabled=False)

    # 失敗的操作不會改到資料。
    assert only_super.role == "super_admin"
    assert only_super.status == "A"


def test_can_demote_one_super_admin_when_another_exists():
    first = make_admin(admin_id=1, email="a@wow.idv.tw", role="super_admin")
    second = make_admin(admin_id=2, email="b@wow.idv.tw", role="super_admin")
    service, _, _, _, _ = make_service([first, second])

    service.set_role(email=first.email, role=Role.REVIEWER)

    assert first.role == "reviewer"
    assert second.role == "super_admin"


def test_disabled_super_admin_does_not_count_as_backup():
    """停用中的 super_admin 不算「還有人可以管」。"""

    active = make_admin(admin_id=1, email="a@wow.idv.tw", role="super_admin")
    inactive = make_admin(
        admin_id=2, email="b@wow.idv.tw", role="super_admin", status="I"
    )
    service, _, _, _, _ = make_service([active, inactive])

    with pytest.raises(LastSuperAdminError):
        service.set_status(email=active.email, enabled=False)


def test_disable_and_enable_toggle_status():
    admin = make_admin(role="reviewer")
    service, _, sessions, audits, _ = make_service([admin])

    service.set_status(email=admin.email, enabled=False)
    assert admin.status == "I"
    assert audits.actions()[-1] == "admin.account.disable"

    service.set_status(email=admin.email, enabled=True)
    assert admin.status == "A"
    assert audits.actions()[-1] == "admin.account.enable"


def test_reset_password_rehashes_unlocks_and_revokes_sessions():
    admin = make_admin(role="reviewer", status="L", failed_attempts=5)
    service, _, sessions, audits, _ = make_service([admin])

    service.reset_password(email=admin.email, password="another-long-password")

    assert admin.status == "A"
    assert admin.failed_attempts == 0
    assert verify_password("another-long-password", admin.password_hash)
    assert audits.actions() == ["admin.account.password_reset"]


def test_unknown_admin_raises_not_found():
    service, _, _, _, _ = make_service()

    with pytest.raises(AdminNotFoundError):
        service.set_role(email="nobody@wow.idv.tw", role=Role.REVIEWER)


def test_list_admins_returns_all():
    service, _, _, _, _ = make_service(
        [
            make_admin(admin_id=1, email="a@wow.idv.tw"),
            make_admin(admin_id=2, email="b@wow.idv.tw", role="reviewer"),
        ]
    )

    assert [admin.email for admin in service.list_admins()] == [
        "a@wow.idv.tw",
        "b@wow.idv.tw",
    ]


def test_role_from_text_rejects_unknown_role():
    assert role_from_text("reviewer") is Role.REVIEWER
    with pytest.raises(ValueError):
        role_from_text("root")
