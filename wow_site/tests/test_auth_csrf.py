"""測試會員操作的請求來源檢查，不連接資料庫。"""

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from backend.config.settings import settings
from backend.security.csrf import require_trusted_origin


@pytest.fixture
def csrf_client(monkeypatch):
    """建立只測試來源檢查的小型 API。"""

    # 固定允許來源，避免受個人的 .env 影響。
    monkeypatch.setattr(
        settings,
        "auth_allowed_origins",
        ["http://localhost:3000"],
    )

    app = FastAPI()

    @app.post(
        "/check",
        dependencies=[Depends(require_trusted_origin)],
    )
    def check():
        return {"success": True}

    with TestClient(app) as client:
        yield client


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "http://localhost:3000"},
        {"Referer": "http://localhost:3000/reset-password"},
    ],
)
def test_trusted_source_is_allowed(csrf_client, headers):
    """可信任 Origin，或沒有 Origin 時的可信任 Referer，應通過。"""

    response = csrf_client.post("/check", headers=headers)

    assert response.status_code == 200
    assert response.json() == {"success": True}


@pytest.mark.parametrize(
    "headers",
    [
        # 不在允許清單的網站。
        {"Origin": "https://untrusted.example"},

        # 主機相同，但連接埠不同。
        {"Origin": "http://localhost:3001"},

        # 無法辨識的 Origin。
        {"Origin": "null"},

        # Origin 不可信時，不能藉由可信 Referer 繞過。
        {
            "Origin": "https://untrusted.example",
            "Referer": "http://localhost:3000/",
        },

        # Origin 與 Referer 都缺少時，先拒絕。
        {},
    ],
)
def test_untrusted_or_missing_source_is_rejected(csrf_client, headers):
    """來源不可信或無法確認時，應回傳 403。"""

    response = csrf_client.post("/check", headers=headers)

    assert response.status_code == 403
    assert response.json() == {
        "detail": "請求來源不被允許"
    }