"""測試註冊 API 的 JSON 與 Cookie 接線。"""

from unittest.mock import Mock
import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.config.settings import settings
from backend.deps import get_auth_service
from backend.routers.auth import FLOW_COOKIE_NAME, router
from backend.services.auth_service import (
    AuthService,
    LoginResult,
    SendRegistrationCodeResult,
)
from backend.services.auth_errors import NotAuthenticatedError
from backend.persistence.mail.base import MailDeliveryError
from backend.services.auth_errors import InvalidPasswordResetTokenError

@pytest.mark.parametrize("is_landlord", [None, False, True])
def test_registration_api_cookie_flow(monkeypatch, is_landlord):
    """寄碼設定 Cookie、核對時帶入，註冊成功後清除。"""

    # TestClient 使用 HTTP，因此本次測試關閉 Secure Cookie。
    # monkeypatch 會在測試結束後還原設定。
    monkeypatch.setattr(settings, "auth_cookie_secure", False)

    service = Mock(spec=AuthService)
    service.send_registration_code.return_value = (
        SendRegistrationCodeResult(
            flow_token="test-flow-token",
            expires_in_seconds=300,
        )
    )

    # 建立只包含會員路由的測試 app，
    # 避免受到房源或圖片偵測功能影響。
    app = FastAPI()
    app.include_router(router, prefix="/api")

    # 替換依賴，不執行真正的資料庫與寄信工具。
    app.dependency_overrides[get_auth_service] = lambda: service

    # 模擬目前 /docs 所在的可信任網站來源。
    with TestClient(
        app,
        headers={"Origin": "http://127.0.0.1:8000"},
    ) as client:
        # 1. 寄碼成功：回應 JSON，並設定流程 Cookie。
        response = client.post(
            "/api/register/send-code",
            json={"email": "test@example.com"},
        )

        assert response.status_code == 200
        assert response.json() == {
            "success": True,
            "message": "已發送驗證碼",
        }

        cookie_header = response.headers["set-cookie"].lower()
        assert "httponly" in cookie_header
        assert "samesite=lax" in cookie_header
        assert "path=/api/register" in cookie_header
        assert client.cookies.get(FLOW_COOKIE_NAME) == "test-flow-token"

        # 2. 同一個 client 會自動帶上符合路徑的 Cookie。
        response = client.post(
            "/api/register/verify-code",
            json={
                "email": "test@example.com",
                "code": "012345",
            },
        )

        assert response.status_code == 200
        assert response.json()["message"] == "驗證成功"

        service.verify_registration_code.assert_called_once_with(
            email="test@example.com",
            code="012345",
            flow_token="test-flow-token",
        )

        # 3. 註冊成功：service 收到流程憑證，Cookie 被清除。
        response = client.post(
            "/api/register",
            json={
                "nickname": "小明",
                "email": "test@example.com",
                "password": "abc12345",
                "confirm_password": "abc12345",
                "agree_terms": True,
                **({"is_landlord": is_landlord} if is_landlord is not None else {}),
            },
        )

        assert response.status_code == 200
        assert response.json() == {
            "success": True,
            "message": "註冊成功",
        }

        service.register.assert_called_once_with(
            nickname="小明",
            email="test@example.com",
            password="abc12345",
            flow_token="test-flow-token",
            is_landlord=is_landlord if is_landlord is not None else False,
        )

        assert client.cookies.get(FLOW_COOKIE_NAME) is None

def test_login_api_sets_session_cookie(monkeypatch):
    """登入成功應設定 Cookie，JSON 只包含公開會員資料。"""

    # 測試使用 HTTP；測試結束後會自動還原設定。
    monkeypatch.setattr(settings, "auth_cookie_secure", False)

    service = Mock(spec=AuthService)
    service.login.return_value = LoginResult(
        user_id=1,
        nickname="測試會員",
        email="test@example.com",
        expires_in_seconds=43200,
        session_token="test-session-token",
    )

    app = FastAPI()
    app.include_router(router, prefix="/api")

    # 替換 service，不操作共用資料庫。
    app.dependency_overrides[get_auth_service] = lambda: service

    with TestClient(
        app,
        headers={"Origin": "http://127.0.0.1:8000"},
    ) as client:
        response = client.post(
            "/api/login",
            json={
                "email": "TEST@example.com",
                "password": "Test12345",
                "remember_me": False,
            },
            headers={"user-agent": "test-browser"},
        )

        assert response.status_code == 200

        # 比對完整回應，確保沒有額外洩漏登入憑證。
        assert response.json() == {
            "success": True,
            "message": "登入成功",
            "user": {
                "id": 1,
                "nickname": "測試會員",
                "email": "test@example.com",
                "is_landlord": False,
            },
        }

        # 確認 Email 正規化後，連同登入選項交給 service。
        service.login.assert_called_once_with(
            email="test@example.com",
            password="Test12345",
            remember_me=False,
            user_agent="test-browser",
        )

        # Cookie 必須可供全站使用，且禁止 JavaScript 讀取。
        cookie_header = response.headers["set-cookie"].lower()

        assert "httponly" in cookie_header
        assert "samesite=lax" in cookie_header
        assert "path=/" in cookie_header
        assert "max-age=43200" in cookie_header
        assert client.cookies.get("wow_session") == "test-session-token"

def test_me_without_login_returns_401():
    """沒有登入 Cookie 時，應回傳 401，不回傳會員資料。"""

    service = Mock(spec=AuthService)
    service.get_current_user.side_effect = NotAuthenticatedError(
        "請先登入"
    )

    app = FastAPI()
    app.include_router(router, prefix="/api")
    app.dependency_overrides[get_auth_service] = lambda: service

    with TestClient(
        app,
        headers={"Origin": "http://127.0.0.1:8000"},
    ) as client:
        response = client.get("/api/me")

        assert response.status_code == 401
        assert response.json() == {"detail": "請先登入"}

        # 沒有 Cookie 時，router 應交給 service 空字串。
        service.get_current_user.assert_called_once_with("")


def test_logout_api_clears_session_cookie(monkeypatch):
    """登出應將憑證交給 service 撤銷，並清除瀏覽器 Cookie。"""

    monkeypatch.setattr(settings, "auth_cookie_secure", False)

    service = Mock(spec=AuthService)
    service.login.return_value = LoginResult(
        user_id=1,
        nickname="測試會員",
        email="test@example.com",
        expires_in_seconds=43200,
        session_token="test-session-token",
    )

    app = FastAPI()
    app.include_router(router, prefix="/api")
    app.dependency_overrides[get_auth_service] = lambda: service

     # 模擬目前 /docs 所在的可信任網站來源。
    with TestClient(
        app,
        headers={"Origin": "http://127.0.0.1:8000"},
    ) as client:
        # 先透過登入路由取得 Cookie，模擬瀏覽器的實際行為。
        login_response = client.post(
            "/api/login",
            json={
                "email": "test@example.com",
                "password": "Test12345",
                "remember_me": False,
            },
        )

        assert login_response.status_code == 200
        assert client.cookies.get("wow_session") == "test-session-token"

        response = client.post("/api/logout")

        assert response.status_code == 200
        assert response.json() == {
            "success": True,
            "message": "登出成功",
        }

        # 確認 router 有將原始憑證交給 service 處理。
        service.logout.assert_called_once_with("test-session-token")

        # 檢查伺服器有要求刪除 Cookie，且 client 已移除它。
        cookie_header = response.headers["set-cookie"].lower()
        assert "max-age=0" in cookie_header
        assert "path=/" in cookie_header
        assert client.cookies.get("wow_session") is None

def test_forgot_password_has_same_response_on_mail_failure():
    """正常處理與寄信失敗時，對外回傳相同訊息。"""

    service = Mock(spec=AuthService)

    app = FastAPI()
    app.include_router(router, prefix="/api")
    app.dependency_overrides[get_auth_service] = lambda: service

    expected = {
        "success": True,
        "message": "若此電子郵件存在，我們已寄出重設連結",
    }

    # 模擬目前 /docs 所在的可信任網站來源。
    with TestClient(
        app,
        headers={"Origin": "http://127.0.0.1:8000"},
    ) as client:
        normal_response = client.post(
            "/api/forgot-password",
            json={"email": "test@example.com"},
        )

        # 模擬郵件服務失敗，不實際連線 SMTP。
        service.forgot_password.side_effect = MailDeliveryError(
            "測試寄信失敗"
        )

        failed_response = client.post(
            "/api/forgot-password",
            json={"email": "test@example.com"},
        )

        # 不因為寄信失敗而回傳不同狀態或洩漏底層錯誤。
        assert normal_response.status_code == 200
        assert failed_response.status_code == 200
        assert normal_response.json() == expected
        assert failed_response.json() == expected


def test_reset_password_invalid_token_returns_400():
    """token 無效時，回傳統一錯誤，不宣告密碼已更新。"""

    service = Mock(spec=AuthService)
    service.reset_password.side_effect = (
        InvalidPasswordResetTokenError("測試用內部錯誤訊息")
    )

    app = FastAPI()
    app.include_router(router, prefix="/api")
    app.dependency_overrides[get_auth_service] = lambda: service

    # 模擬目前 /docs 所在的可信任網站來源。
    with TestClient(
        app,
        headers={"Origin": "http://127.0.0.1:8000"},
    ) as client:
        response = client.post(
            "/api/reset-password",
            json={
                "token": "invalid-token",
                "new_password": "New12345",
                "confirm_password": "New12345",
            },
        )

        assert response.status_code == 400
        assert response.json() == {
            "detail": "重設連結無效或已過期，請重新申請"
        }

        # 確認格式驗證通過後，資料有正確交給 service。
        service.reset_password.assert_called_once_with(
            token="invalid-token",
            new_password="New12345",
        )

        # 失敗時不應執行成功路徑的 Cookie 清除。
        assert "set-cookie" not in response.headers
