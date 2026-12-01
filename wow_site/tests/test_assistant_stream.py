"""AI 助手的 SSE 路由測試：事件格式、錯誤事件與頻率限制。"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from backend.config.settings import settings
from backend.deps import get_assistant_service
from backend.main import app
from backend.routers.auth import get_current_user
from backend.services.assistant_service import AssistantUnavailableError
from tests.fakes import FakeAssistantService, FakeUser

client = TestClient(app)
ORIGIN = {"Origin": "http://localhost:3000"}


def _parse(body: str) -> list[dict]:
    events = []
    for chunk in body.split("\n\n"):
        line = next((row for row in chunk.split("\n") if row.startswith("data:")), None)
        if line:
            events.append(json.loads(line[len("data:") :].strip()))
    return events


class FailingAssistant:
    def chat_events(self, request, user_id):
        raise AssistantUnavailableError("AI 助手目前無法使用")
        yield  # pragma: no cover


@pytest.fixture(autouse=True)
def _auth():
    app.dependency_overrides[get_current_user] = lambda: FakeUser(99)
    yield
    app.dependency_overrides.clear()


def test_chat_streams_sse_events() -> None:
    app.dependency_overrides[get_assistant_service] = lambda: FakeAssistantService()
    response = client.post(
        "/api/assistant/chat", json={"message": "我想找大安區"}, headers=ORIGIN
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")

    events = _parse(response.text)
    assert events[0] == {
        "type": "status",
        "step": "understanding",
        "label": "正在理解…",
    }
    assert events[-1]["type"] == "result"
    assert events[-1]["conversation_id"] == 1


def test_chat_streams_error_event_when_unavailable() -> None:
    app.dependency_overrides[get_assistant_service] = lambda: FailingAssistant()
    response = client.post(
        "/api/assistant/chat", json={"message": "我想找大安區"}, headers=ORIGIN
    )
    assert response.status_code == 200
    events = _parse(response.text)
    assert events == [
        {"type": "error", "detail": "AI 助手目前無法使用"}
    ]


def test_chat_requires_login() -> None:
    app.dependency_overrides.pop(get_current_user)
    app.dependency_overrides[get_assistant_service] = lambda: FakeAssistantService()
    response = client.post(
        "/api/assistant/chat", json={"message": "hi"}, headers=ORIGIN
    )
    assert response.status_code == 401


def test_chat_requires_trusted_origin() -> None:
    app.dependency_overrides[get_assistant_service] = lambda: FakeAssistantService()
    assert client.post("/api/assistant/chat", json={"message": "hi"}).status_code == 403


def test_chat_rate_limit(monkeypatch) -> None:
    app.dependency_overrides[get_assistant_service] = lambda: FakeAssistantService()
    # 用獨立的會員 id，避免与其他測試共用桶子。
    app.dependency_overrides[get_current_user] = lambda: FakeUser(4242)
    monkeypatch.setattr(settings, "assistant_rate_limit", 1)
    monkeypatch.setattr(settings, "assistant_rate_window_seconds", 3600)

    first = client.post("/api/assistant/chat", json={"message": "hi"}, headers=ORIGIN)
    second = client.post("/api/assistant/chat", json={"message": "hi"}, headers=ORIGIN)
    assert first.status_code == 200
    assert second.status_code == 429
    assert int(second.headers["Retry-After"]) > 0
