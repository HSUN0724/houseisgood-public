"""管理員登入流程的測試（不連資料庫）。"""

from datetime import datetime, timedelta, timezone

import pytest

from backend.config.settings import Settings
from backend.security.tokens import hash_token
from backend.services import admin_auth_service as service_module
from backend.services.admin_auth_service import AdminAuthService
from backend.services.admin_errors import (
    AdminNotAuthenticatedError,
    InvalidAdminCredentialsError,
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


def make_service(admin=None):
    admins = FakeAdminRepository([admin] if admin else [])
    sessions = FakeSessionRepository()
    audits = FakeAuditRepository()
    uow = FakeUnitOfWork()
    service = AdminAuthService(admins, sessions, audits, uow, Settings())
    return service, admins, sessions, audits, uow


# ---- 登入成功 ----


def test_login_creates_session_with_hashed_token():
    admin = make_admin()
    service, _, sessions, audits, uow = make_service(admin)

    result = service.login(email="OPS@wow.idv.tw", password=PASSWORD)

    # 回應帶原始 token，資料庫只存雜湊。
    assert result.session_token
    assert len(sessions.rows) == 1
    stored = sessions.rows[0]
    assert stored.token_hash == hash_token(result.session_token)
    assert stored.token_hash != result.session_token
    assert stored.admin_id == admin.admin_id
    assert stored.expires_at > datetime.now(timezone.utc)
    assert result.role.value == "super_admin"
    assert result.expires_in_seconds == Settings().admin_session_ttl_seconds

    # 成功登入會清掉失敗次數並更新時間。
    assert admin.failed_attempts == 0
    assert admin.locked_until is None
    assert admin.last_login_at is not None
    assert uow.commits == 1
    assert audits.actions() == ["admin.login.success"]
    # 稽核不含密碼或 token。
    dumped = str(audits.details())
    assert PASSWORD not in dumped
    assert result.session_token not in dumped


def test_login_failure_locks_after_five_attempts():
    admin = make_admin()
    service, _, sessions, audits, _ = make_service(admin)
    settings = Settings()

    for _ in range(settings.admin_login_max_attempts):
        with pytest.raises(InvalidAdminCredentialsError):
            service.login(email=admin.email, password="wrong-password")

    assert admin.status == "L"
    assert admin.locked_until is not None
    assert sessions.rows == []
    assert audits.actions().count("admin.login.failure") == settings.admin_login_max_attempts
    assert audits.details()[-1]["reason"] == "bad_password"

    # 鎖定期間即使密碼正確也不放行。
    with pytest.raises(InvalidAdminCredentialsError):
        service.login(email=admin.email, password=PASSWORD)
    assert audits.details()[-1]["reason"] == "locked"


def test_login_recovers_after_lock_expires():
    admin = make_admin(
        status="L",
        failed_attempts=5,
        locked_until=datetime.now(timezone.utc) - timedelta(minutes=1),
    )
    service, _, sessions, _, _ = make_service(admin)

    result = service.login(email=admin.email, password=PASSWORD)

    assert result.session_token
    assert admin.status == "A"
    assert admin.failed_attempts == 0
    assert len(sessions.rows) == 1


def test_disabled_admin_cannot_login():
    admin = make_admin(status="I")
    service, _, sessions, audits, _ = make_service(admin)

    with pytest.raises(InvalidAdminCredentialsError):
        service.login(email=admin.email, password=PASSWORD)

    assert sessions.rows == []
    assert audits.details()[-1]["reason"] == "disabled"


def test_unknown_email_still_runs_password_check(monkeypatch):
    """帳號不存在時也要跑一次雜湊比對，避免用回應時間判斷帳號存在。"""

    calls = []

    def fake_verify(password, password_hash):
        calls.append(password_hash)
        return False

    monkeypatch.setattr(service_module, "verify_password", fake_verify)

    service, _, sessions, audits, _ = make_service()

    with pytest.raises(InvalidAdminCredentialsError):
        service.login(email="nobody@wow.idv.tw", password="whatever")

    assert len(calls) == 1
    assert calls[0]  # 假雜湊不可為空
    assert sessions.rows == []
    assert audits.details()[-1]["reason"] == "unknown_email"
    assert audits.details()[-1]["email"] == "nobody@wow.idv.tw"


def test_unknown_role_is_rejected_and_sessions_revoked():
    admin = make_admin(role="root")
    service, _, sessions, _, _ = make_service(admin)

    with pytest.raises(InvalidAdminCredentialsError):
        service.login(email=admin.email, password=PASSWORD)

    # 建了 session 但角色不認得，必須撤銷，且不把 token 交給呼叫端。
    assert all(row.revoked_at is not None for row in sessions.rows)


# ---- 每次請求的身分確認 ----


def login(service):
    return service.login(email="ops@wow.idv.tw", password=PASSWORD)


def test_authenticate_returns_permissions():
    service, _, _, _, _ = make_service(make_admin(role="reviewer"))
    result = login(service)

    principal = service.authenticate(result.session_token)

    assert principal.role.value == "reviewer"
    assert {perm.value for perm in principal.permissions} == {
        "dashboard:view",
        "job:view",
        "landlord:view",
        "landlord:review",
        "landlord:pii",
    }


def test_authenticate_rejects_missing_or_unknown_token():
    service, _, _, _, _ = make_service(make_admin())

    with pytest.raises(AdminNotAuthenticatedError):
        service.authenticate("")

    with pytest.raises(AdminNotAuthenticatedError):
        service.authenticate("not-a-real-token")


def test_authenticate_rejects_revoked_and_expired_sessions():
    service, _, sessions, _, _ = make_service(make_admin())
    result = login(service)

    sessions.rows[0].revoked_at = datetime.now(timezone.utc)
    with pytest.raises(AdminNotAuthenticatedError):
        service.authenticate(result.session_token)

    sessions.rows[0].revoked_at = None
    sessions.rows[0].expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    with pytest.raises(AdminNotAuthenticatedError):
        service.authenticate(result.session_token)


def test_authenticate_rejects_disabled_admin():
    admin = make_admin()
    service, _, sessions, _, _ = make_service(admin)
    result = login(service)

    admin.status = "I"
    with pytest.raises(AdminNotAuthenticatedError):
        service.authenticate(result.session_token)


def test_authenticate_revokes_idle_session():
    service, _, sessions, _, uow = make_service(make_admin())
    result = login(service)

    sessions.rows[0].last_seen_at = datetime.now(timezone.utc) - timedelta(hours=2)

    with pytest.raises(AdminNotAuthenticatedError):
        service.authenticate(result.session_token)

    assert sessions.rows[0].revoked_at is not None
    assert uow.commits >= 2  # 登入一次 + 撤銷一次


def test_last_seen_is_not_written_on_every_request():
    service, _, sessions, _, uow = make_service(make_admin())
    result = login(service)
    commits_after_login = uow.commits

    # 剛剛更新過：連續兩個請求都不該再寫入。
    service.authenticate(result.session_token)
    service.authenticate(result.session_token)
    assert uow.commits == commits_after_login

    # 超過節流間隔才更新一次。
    sessions.rows[0].last_seen_at = datetime.now(timezone.utc) - timedelta(
        seconds=Settings().admin_session_touch_seconds + 1
    )
    service.authenticate(result.session_token)
    assert uow.commits == commits_after_login + 1


# ---- 登出 ----


def test_logout_revokes_session_and_audits():
    service, _, sessions, audits, _ = make_service(make_admin())
    result = login(service)

    service.logout(result.session_token)

    assert sessions.rows[0].revoked_at is not None
    assert audits.actions()[-1] == "admin.logout"

    # 重複登出不會出錯，也不再寫稽核。
    service.logout(result.session_token)
    assert audits.actions().count("admin.logout") == 1


def test_logout_without_token_is_noop():
    service, _, sessions, audits, _ = make_service(make_admin())

    service.logout("")

    assert sessions.rows == []
    assert audits.entries == []
