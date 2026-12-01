"""測試註冊寄碼流程，不連接外部服務。"""

from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from backend.config.settings import Settings
from backend.models.user import EmailVerification, User, UserSession, PasswordResetToken
from backend.persistence.db.unit_of_work import UnitOfWork
from backend.persistence.mail.base import MailSender
from backend.repositories.protocols import (
    EmailVerificationRepositoryProtocol,
    UserRepositoryProtocol,
    SessionRepositoryProtocol,
    PasswordResetRepositoryProtocol,
)
from backend.security.tokens import (
    hash_token,
    verify_verification_code,
    hash_verification_code,
)
from backend.services.auth_errors import (
    InvalidVerificationCodeError,
    VerificationResendTooSoonError,
    VerificationCodeExpiredError,
    RegistrationNotVerifiedError,
    InvalidCredentialsError,
    AccountUnavailableError,
    InvalidPasswordResetTokenError,
)
from backend.services.auth_service import AuthService
from backend.security.passwords import hash_password, verify_password
from urllib.parse import parse_qs, urlsplit

@pytest.fixture
def context():
    """每個測試取得獨立的工具，避免互相影響。"""

    # Mock 只模擬互動，不會真的執行 SQL 或寄信。
    users = Mock(spec=UserRepositoryProtocol)
    verifications = Mock(spec=EmailVerificationRepositoryProtocol)
    mail = Mock(spec=MailSender)
    uow = Mock(spec=UnitOfWork)
    sessions = Mock(spec=SessionRepositoryProtocol)
    password_resets = Mock(spec=PasswordResetRepositoryProtocol)

    # 明確指定測試設定，不讀取個人的 .env。
    settings = Settings(
        _env_file=None,
        auth_code_secret="test-only-secret",
        auth_code_ttl_seconds=300,
        auth_code_resend_seconds=60,
    )

    # 預設情境：Email 尚未註冊，也沒有驗證紀錄。
    users.get_by_email.return_value = None
    verifications.get_by_email.return_value = None

    service = AuthService(
        users=users,
        verifications=verifications,
        sessions=sessions,
        mail_sender=mail,
        uow=uow,
        settings=settings,
        password_resets=password_resets,
    )

    return service, verifications, mail, uow


def test_first_send_saves_hashes_and_sends_code(context):
    """首次寄送：保存的雜湊必須對應寄出的驗證碼及流程憑證。"""

    service, verifications, mail, uow = context

    result = service.send_registration_code("test@example.com")

    verifications.add.assert_called_once()
    record = verifications.add.call_args.args[0]

    mail.send_registration_code.assert_called_once()
    sent = mail.send_registration_code.call_args.kwargs

    assert sent["email"] == "test@example.com"
    assert len(sent["code"]) == 6
    assert sent["code"].isascii() and sent["code"].isdigit()
    assert sent["expires_in_minutes"] == 5

    # 確認存入的雜湊能核對本次寄出的驗證碼。
    assert verify_verification_code(
        email=record.email,
        code=sent["code"],
        stored_hash=record.code_hash,
        secret_key="test-only-secret",
    )

    # 瀏覽器取得的流程憑證，也必須對應資料庫中的雜湊。
    assert record.flow_token_hash == hash_token(result.flow_token)
    assert result.expires_in_seconds == 300
    assert (record.expires_at - record.last_sent_at).total_seconds() == 300

    uow.commit.assert_called_once()
    uow.rollback.assert_not_called()


def test_resend_too_soon_does_not_send_mail(context):
    """剛寄過驗證碼，不可以立即重寄。"""

    service, verifications, mail, uow = context

    verifications.get_by_email.return_value = EmailVerification(
        email="test@example.com",
        code_hash="0" * 64,
        flow_token_hash="1" * 64,
        last_sent_at=datetime.now(timezone.utc),
    )

    with pytest.raises(VerificationResendTooSoonError) as captured:
        service.send_registration_code("test@example.com")

    assert 0 < captured.value.retry_after_seconds <= 60

    # 被拒絕時不能寄信，也不能提交變更。
    mail.send_registration_code.assert_not_called()
    verifications.add.assert_not_called()
    uow.commit.assert_not_called()
    uow.rollback.assert_called_once()

@pytest.fixture
def verification_record(context):
    """準備一筆尚未過期、尚未驗證的註冊紀錄。"""

    _, verifications, _, _ = context
    now = datetime.now(timezone.utc)

    record = EmailVerification(
        email="test@example.com",
        code_hash=hash_verification_code(
            "test@example.com",
            "012345",
            "test-only-secret",
        ),
        flow_token_hash=hash_token("test-flow-token"),
        expires_at=now + timedelta(minutes=5),
        last_sent_at=now,
        failed_attempts=0,
        verified_at=None,
        consumed_at=None,
    )

    verifications.get_by_email.return_value = record
    return record


def test_correct_code_records_verification_time(
    context,
    verification_record,
):
    """正確驗證碼：記錄成功時間並提交交易。"""

    service, _, mail, uow = context

    service.verify_registration_code(
        email="test@example.com",
        code="012345",
        flow_token="test-flow-token",
    )

    assert verification_record.verified_at is not None
    assert verification_record.failed_attempts == 0

    uow.commit.assert_called_once()
    uow.rollback.assert_not_called()

    # 核對驗證碼不應再次寄信。
    mail.send_registration_code.assert_not_called()


def test_wrong_code_commits_failed_attempt(
    context,
    verification_record,
):
    """錯誤驗證碼：先保存失敗次數，再拋出業務錯誤。"""

    service, _, _, uow = context

    with pytest.raises(InvalidVerificationCodeError):
        service.verify_registration_code(
            email="test@example.com",
            code="999999",
            flow_token="test-flow-token",
        )

    assert verification_record.failed_attempts == 1
    assert verification_record.verified_at is None

    # 即使對外回報驗證失敗，失敗次數仍需要提交。
    uow.commit.assert_called_once()
    uow.rollback.assert_not_called()

def test_expired_code_is_rejected(context, verification_record):
    """即使驗證碼正確，超過有效期限也不能驗證。"""

    service, _, _, uow = context

    # 將到期時間設為一秒前，模擬驗證碼已過期。
    verification_record.expires_at = (
        datetime.now(timezone.utc) - timedelta(seconds=1)
    )

    with pytest.raises(VerificationCodeExpiredError):
        service.verify_registration_code(
            email="test@example.com",
            code="012345",
            flow_token="test-flow-token",
        )

    assert verification_record.verified_at is None
    assert verification_record.failed_attempts == 0

    uow.commit.assert_not_called()
    uow.rollback.assert_called_once()


def test_wrong_flow_token_is_rejected(context, verification_record):
    """知道 Email 和驗證碼，仍需持有正確的註冊流程憑證。"""

    service, _, _, uow = context

    with pytest.raises(InvalidVerificationCodeError):
        service.verify_registration_code(
            email="test@example.com",
            code="012345",
            flow_token="another-flow-token",
        )

    assert verification_record.verified_at is None

    # 流程憑證不符，不增加該紀錄的驗證碼錯誤次數。
    assert verification_record.failed_attempts == 0

    uow.commit.assert_not_called()
    uow.rollback.assert_called_once()

@pytest.mark.parametrize("is_landlord", [False, True])
def test_register_creates_user_and_consumes_verification(
    context,
    verification_record,
    is_landlord,
):
    """已驗證的 Email 可以註冊，成功後消耗驗證資格。"""

    service, _, _, uow = context

    verification_record.verified_at = datetime.now(timezone.utc)

    service.register(
        nickname="小明",
        email="test@example.com",
        password="abc12345",
        flow_token="test-flow-token",
        is_landlord=is_landlord,
    )

    service.users.add.assert_called_once()
    user = service.users.add.call_args.args[0]

    assert user.email == "test@example.com"
    assert user.user_name == "小明"
    assert user.is_landlord is is_landlord

    # 確認保存的是可核對的密碼雜湊，而非明文密碼。
    assert user.password_hash != "abc12345"
    assert verify_password("abc12345", user.password_hash)

    assert user.email_verified_at == verification_record.verified_at
    assert verification_record.consumed_at is not None

    uow.commit.assert_called_once()
    uow.rollback.assert_not_called()


def test_register_rejects_unverified_email(
    context,
    verification_record,
):
    """只有收到驗證碼，尚未核對成功，不可以建立帳號。"""

    service, _, _, uow = context

    # fixture 預設 verified_at=None，代表尚未驗證。
    with pytest.raises(RegistrationNotVerifiedError):
        service.register(
            nickname="小明",
            email="test@example.com",
            password="abc12345",
            flow_token="test-flow-token",
        )

    service.users.add.assert_not_called()
    assert verification_record.consumed_at is None

    uow.commit.assert_not_called()
    uow.rollback.assert_called_once()


def test_register_rejects_consumed_verification(
    context,
    verification_record,
):
    """已使用的驗證資格，即使尚未過期，也不可以再次註冊。"""

    service, _, _, uow = context

    now = datetime.now(timezone.utc)
    verification_record.verified_at = now
    verification_record.consumed_at = now

    with pytest.raises(RegistrationNotVerifiedError):
        service.register(
            nickname="小明",
            email="test@example.com",
            password="abc12345",
            flow_token="test-flow-token",
        )

    service.users.add.assert_not_called()

    uow.commit.assert_not_called()
    uow.rollback.assert_called_once()

@pytest.fixture
def login_user(context):
    """準備一位已驗證、可正常登入的測試會員。"""

    service, _, _, _ = context

    user = User(
        user_id=1,
        email="test@example.com",
        user_name="測試會員",
        password_hash=hash_password("Test12345"),
        password_algo="argon2id",
        status="A",
        failed_attempts=0,
        locked_until=None,
        email_verified_at=datetime.now(timezone.utc),
    )

    service.users.get_by_email.return_value = user
    return user


@pytest.mark.parametrize(
    "remember_me, expected_ttl",
    [
        (False, 43200),    # 一般登入：十二小時。
        (True, 2592000),  # 記住我：三十天。
    ],
)
@pytest.mark.parametrize("is_landlord", [False, True])
def test_login_success(
    context,
    login_user,
    remember_me,
    expected_ttl,
    is_landlord,
):
    """正確密碼可登入，並依記住我設定 session 效期。"""

    service, _, _, uow = context

    # 登入結果保留註冊身分，供前端判斷房客／房東。
    login_user.is_landlord = is_landlord

    result = service.login(
        email="test@example.com",
        password="Test12345",
        remember_me=remember_me,
        user_agent="test-browser",
    )
    
    # 確認登入查詢有要求鎖定會員資料列。
    service.users.get_by_email.assert_called_once_with(
        "test@example.com",
        for_update=True,
    )

    assert result.user_id == login_user.user_id
    assert result.nickname == "測試會員"
    assert result.is_landlord is is_landlord
    assert result.expires_in_seconds == expected_ttl

    service.sessions.add.assert_called_once()
    session = service.sessions.add.call_args.args[0]

    # 資料庫保存的雜湊必須對應回傳給 router 的憑證。
    assert session.token_hash == hash_token(result.session_token)
    assert session.user_id == login_user.user_id
    assert session.user_agent == "test-browser"

    # service 使用同一個時間設定登入時間與 session 效期。
    assert (
        session.expires_at - login_user.last_login_at
    ).total_seconds() == expected_ttl

    assert login_user.failed_attempts == 0
    assert login_user.locked_until is None

    uow.commit.assert_called_once()
    uow.rollback.assert_not_called()


def test_wrong_password_saves_failed_attempt(context, login_user):
    """密碼錯誤時保存失敗次數，不建立 session。"""

    service, _, _, uow = context

    with pytest.raises(InvalidCredentialsError):
        service.login(
            email="test@example.com",
            password="Wrong12345",
            remember_me=False,
        )

    assert login_user.failed_attempts == 1

    service.sessions.add.assert_not_called()
    uow.commit.assert_called_once()
    uow.rollback.assert_not_called()


def test_wrong_password_locks_account_at_limit(context, login_user):
    """連續失敗達五次時，鎖定十五分鐘。"""

    service, _, _, uow = context

    # 明確固定本次測試的門檻，不依賴個人的環境設定。
    service.settings.auth_login_max_attempts = 5
    service.settings.auth_login_lock_seconds = 900
    login_user.failed_attempts = 4

    before = datetime.now(timezone.utc)

    with pytest.raises(InvalidCredentialsError):
        service.login(
            email="test@example.com",
            password="Wrong12345",
            remember_me=False,
        )

    after = datetime.now(timezone.utc)

    assert login_user.failed_attempts == 5
    assert login_user.status == "L"

    assert (
        before + timedelta(seconds=900)
        <= login_user.locked_until
        <= after + timedelta(seconds=900)
    )

    service.sessions.add.assert_not_called()
    uow.commit.assert_called_once()
    uow.rollback.assert_not_called()

def test_locked_account_cannot_login(context, login_user):
    """即使密碼正確，鎖定尚未到期也不允許登入。"""

    service, _, _, uow = context

    login_user.status = "L"
    login_user.failed_attempts = 5
    login_user.locked_until = (
        datetime.now(timezone.utc) + timedelta(minutes=15)
    )

    with pytest.raises(AccountUnavailableError):
        service.login(
            email="test@example.com",
            password="Test12345",
            remember_me=False,
        )

    assert login_user.status == "L"
    assert login_user.failed_attempts == 5

    service.sessions.add.assert_not_called()
    uow.commit.assert_not_called()
    uow.rollback.assert_called_once()


def test_expired_lock_allows_login(context, login_user):
    """鎖定已到期，正確密碼可以登入並清除鎖定資料。"""

    service, _, _, uow = context

    login_user.status = "L"
    login_user.failed_attempts = 5
    login_user.locked_until = (
        datetime.now(timezone.utc) - timedelta(seconds=1)
    )

    result = service.login(
        email="test@example.com",
        password="Test12345",
        remember_me=False,
    )

    assert result.user_id == login_user.user_id
    assert login_user.status == "A"
    assert login_user.failed_attempts == 0
    assert login_user.locked_until is None

    service.sessions.add.assert_called_once()
    uow.commit.assert_called_once()
    uow.rollback.assert_not_called()

def test_logout_revokes_current_session(context):
    """登出必須保存撤銷時間，不能只刪除瀏覽器 Cookie。"""

    service, _, _, uow = context

    session = UserSession(
        user_id=1,
        token_hash=hash_token("test-session-token"),
        expires_at=datetime.now(timezone.utc) + timedelta(hours=12),
        revoked_at=None,
    )

    service.sessions.get_active_by_token_hash.return_value = session

    before = datetime.now(timezone.utc)
    service.logout("test-session-token")
    after = datetime.now(timezone.utc)

    # 確認查詢使用的是雜湊，不是原始憑證。
    service.sessions.get_active_by_token_hash.assert_called_once_with(
        hash_token("test-session-token")
    )

    assert session.revoked_at is not None
    assert before <= session.revoked_at <= after

    uow.commit.assert_called_once()
    uow.rollback.assert_not_called()

def test_forgot_password_sends_reset_link(context, login_user):
    """寄出的連結必須對應保存的 token 雜湊，效期為三十分鐘。"""

    service, _, mail, uow = context

    # 預設值指向本機前端；正式環境由 `.env` 的 AUTH_RESET_PAGE_URL 覆寫。
    assert service.settings.auth_reset_page_url == (
        "http://localhost:3000/reset-password"
    )
    service.settings.auth_reset_ttl_seconds = 1800

    before = datetime.now(timezone.utc)
    service.forgot_password(email="test@example.com")
    after = datetime.now(timezone.utc)

    service.password_resets.add.assert_called_once()
    record = service.password_resets.add.call_args.args[0]

    mail.send_password_reset.assert_called_once()
    sent = mail.send_password_reset.call_args.kwargs

    assert sent["email"] == login_user.email
    assert sent["expires_in_minutes"] == 30

    # 從信件網址取出原始 token，確認它能對應資料庫雜湊。
    page = urlsplit(sent["reset_url"])
    query = parse_qs(page.query)

    assert page.scheme == "http"
    assert page.netloc == "localhost:3000"
    assert page.path == "/reset-password"
    assert len(query["token"]) == 1

    token = query["token"][0]
    assert token
    assert record.token_hash == hash_token(token)
    assert record.user_id == login_user.user_id

    assert (
        before + timedelta(seconds=1800)
        <= record.expires_at
        <= after + timedelta(seconds=1800)
    )

    uow.commit.assert_called_once()
    uow.rollback.assert_not_called()


def test_forgot_password_unknown_email_does_not_send(context):
    """不存在的帳號不寄信，但流程正常結束。"""

    service, _, mail, uow = context

    # context 預設查不到會員，這裡明確標示測試情境。
    service.users.get_by_email.return_value = None

    result = service.forgot_password(
        email="unknown@example.com"
    )

    assert result is None

    service.password_resets.add.assert_not_called()
    mail.send_password_reset.assert_not_called()

    uow.commit.assert_called_once()
    uow.rollback.assert_not_called()

@pytest.fixture
def reset_record(context, login_user):
    """準備一份未過期、尚未使用的重設憑證。"""

    service, _, _, _ = context

    record = PasswordResetToken(
        user_id=login_user.user_id,
        token_hash=hash_token("test-reset-token"),
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=30),
        used_at=None,
    )

    service.password_resets.get_by_token_hash.return_value = record
    service.users.get_by_id.return_value = login_user

    return record


def test_reset_password_updates_password_and_revokes_sessions(
    context,
    login_user,
    reset_record,
):
    """成功重設：新密碼生效、舊密碼失效、憑證消耗、登入撤銷。"""

    service, _, _, uow = context
    before = datetime.now(timezone.utc)

    service.reset_password(
        token="test-reset-token",
        new_password="New12345",
    )
    
    # 確認重設密碼時，只查詢一次指定會員，
    # 並要求鎖定會員資料列，避免同時更新同一會員的密碼。
    service.users.get_by_id.assert_called_once_with(
        login_user.user_id,
        for_update=True,
    )    

    after = datetime.now(timezone.utc)

    assert verify_password("New12345", login_user.password_hash)
    assert not verify_password("Test12345", login_user.password_hash)
    assert login_user.password_algo == "argon2id"

    assert before <= login_user.password_changed_at <= after
    assert reset_record.used_at == login_user.password_changed_at

    service.password_resets.get_by_token_hash.assert_called_once_with(
        hash_token("test-reset-token"),
        for_update=True,
    )
    service.sessions.revoke_all_for_user.assert_called_once_with(
        login_user.user_id
    )

    uow.commit.assert_called_once()
    uow.rollback.assert_not_called()


@pytest.mark.parametrize("invalid_state", ["expired", "used"])
def test_reset_password_rejects_invalid_token(
    context,
    login_user,
    reset_record,
    invalid_state,
):
    """過期或已使用的憑證，不可修改密碼或撤銷 session。"""

    service, _, _, uow = context
    original_hash = login_user.password_hash

    if invalid_state == "expired":
        reset_record.expires_at = (
            datetime.now(timezone.utc) - timedelta(seconds=1)
        )
    else:
        reset_record.used_at = datetime.now(timezone.utc)

    with pytest.raises(InvalidPasswordResetTokenError):
        service.reset_password(
            token="test-reset-token",
            new_password="New12345",
        )

    assert login_user.password_hash == original_hash

    service.sessions.revoke_all_for_user.assert_not_called()
    uow.commit.assert_not_called()
    uow.rollback.assert_called_once()
