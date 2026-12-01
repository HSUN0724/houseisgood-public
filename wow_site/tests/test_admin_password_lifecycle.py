"""密碼生命週期：一次性密碼、必須變更、過期（不連資料庫）。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from backend.config.settings import Settings
from backend.security.passwords import generate_password
from backend.security.tokens import hash_token
from backend.services.admin_auth_service import AdminAuthService
from backend.services.admin_errors import (
    WeakAdminPasswordError,
    WrongAdminPasswordError,
)
from tests.admin_fakes import (
    FakeAdminRepository,
    FakeAuditRepository,
    FakeSessionRepository,
    FakeUnitOfWork,
    PASSWORD,
    make_admin,
    make_session,
)

NEW_PASSWORD = "another-strong-password"


def make_service(admin):
    admins = FakeAdminRepository([admin])
    sessions = FakeSessionRepository()
    audits = FakeAuditRepository()
    uow = FakeUnitOfWork()
    settings = Settings(_env_file=None)
    return (
        AdminAuthService(admins, sessions, audits, uow, settings),
        admins,
        sessions,
        audits,
        uow,
        settings,
    )


def login(service):
    return service.login(email="ops@wow.idv.tw", password=PASSWORD)


# ---- 旗標 ----


def test_new_account_must_change_password():
    admin = make_admin()
    admin.must_change_password = True
    admin.password_expires_at = datetime.now(timezone.utc) + timedelta(days=30)
    service, *_ = make_service(admin)

    result = login(service)

    assert result.must_change_password is True
    assert result.password_expired is False


def test_expired_password_is_treated_as_must_change():
    admin = make_admin()
    admin.must_change_password = False
    admin.password_expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    service, *_ = make_service(admin)

    result = login(service)

    assert result.must_change_password is True
    assert result.password_expired is True


def test_normal_account_has_no_flags():
    admin = make_admin()
    admin.must_change_password = False
    admin.password_expires_at = datetime.now(timezone.utc) + timedelta(days=30)
    service, *_ = make_service(admin)

    result = login(service)

    assert result.must_change_password is False
    assert result.password_expired is False


def test_authenticate_carries_the_flags():
    admin = make_admin()
    admin.must_change_password = True
    service, _, sessions, *_ = make_service(admin)
    result = login(service)

    principal = service.authenticate(result.session_token)

    assert principal.must_change_password is True


# ---- 變更密碼 ----


def _logged_in(admin, **overrides):
    service, admins, sessions, audits, uow, settings = make_service(admin)
    result = login(service)
    for name, value in overrides.items():
        setattr(admin, name, value)
    return service, sessions, audits, uow, settings, result


def test_change_password_clears_flag_and_extends_expiry():
    admin = make_admin()
    admin.must_change_password = True
    service, sessions, audits, uow, settings, result = _logged_in(admin)

    service.change_password(
        result.session_token,
        current_password=PASSWORD,
        new_password=NEW_PASSWORD,
        ip="1.2.3.4",
    )

    assert admin.must_change_password is False
    assert admin.password_changed_at is not None
    expected = datetime.now(timezone.utc) + timedelta(
        days=settings.admin_password_ttl_days
    )
    assert abs((admin.password_expires_at - expected).total_seconds()) < 60
    assert audits.actions()[-1] == "admin.password.change"


def test_change_password_keeps_current_session_and_revokes_others():
    admin = make_admin()
    admin.must_change_password = True
    service, _admins, sess, audits, uow, settings = make_service(admin)
    result = login(service)

    # 另一台裝置也登入中。
    from backend.models.admin import AdminSession

    other = make_session(
        AdminSession(
            session_id=uuid4(),
            admin_id=admin.admin_id,
            token_hash=hash_token("other-token"),
            ip="9.9.9.9",
            created_at=datetime.now(timezone.utc),
            last_seen_at=datetime.now(timezone.utc),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        )
    )
    sess.rows.append(other)

    service.change_password(
        result.session_token,
        current_password=PASSWORD,
        new_password=NEW_PASSWORD,
    )

    live = [row for row in sess.rows if row.revoked_at is None]
    assert len(live) == 1
    # 目前這台保留登入；另一台被登出。
    assert live[0].token_hash == hash_token(result.session_token)
    assert other.revoked_at is not None


def test_change_password_rejects_wrong_current():
    admin = make_admin()
    service, *_ = make_service(admin)
    result = login(service)

    with pytest.raises(WrongAdminPasswordError):
        service.change_password(
            result.session_token,
            current_password="wrong-password",
            new_password=NEW_PASSWORD,
        )


def test_change_password_rejects_short_or_same_password():
    admin = make_admin()
    service, *_ = make_service(admin)
    result = login(service)

    with pytest.raises(WeakAdminPasswordError):
        service.change_password(
            result.session_token,
            current_password=PASSWORD,
            new_password="short",
        )

    with pytest.raises(WeakAdminPasswordError):
        service.change_password(
            result.session_token,
            current_password=PASSWORD,
            new_password=PASSWORD,
        )


# ---- 產生一次性密碼 ----


def test_generated_password_is_long_and_unique():
    first = generate_password()
    second = generate_password()

    assert len(first) == 20
    assert first != second
    # 不含容易看錯的字元。
    assert not set(first) & set("0O1lI")


def test_generate_password_rejects_short_length():
    with pytest.raises(ValueError):
        generate_password(8)
