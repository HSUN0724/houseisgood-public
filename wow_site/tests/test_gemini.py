"""Gemini 呼叫的重試行為（假 httpx.post，不需網路）。"""

from __future__ import annotations

import httpx
import pytest

from backend.integrations import gemini

URL = "https://example.test"


def _call() -> dict:
    return gemini.generate(
        api_key="k", model="m", system_instruction="s", contents=[]
    )


def _fake_post(monkeypatch, outcomes: list) -> list:
    calls: list = []

    def post(url, **kwargs):
        calls.append(kwargs)
        outcome = outcomes[len(calls) - 1]
        if isinstance(outcome, Exception):
            raise outcome
        return httpx.Response(outcome, json={"ok": outcome}, request=httpx.Request("POST", URL))

    monkeypatch.setattr(gemini.httpx, "post", post)
    return calls


def test_retries_once_after_timeout(monkeypatch):
    calls = _fake_post(monkeypatch, [httpx.ReadTimeout("slow"), 200])
    assert _call() == {"ok": 200}
    assert len(calls) == 2


def test_retries_transient_status(monkeypatch):
    calls = _fake_post(monkeypatch, [503, 200])
    assert _call() == {"ok": 200}
    assert len(calls) == 2


def test_gives_up_after_attempts(monkeypatch):
    calls = _fake_post(monkeypatch, [httpx.ReadTimeout("slow"), httpx.ReadTimeout("slow")])
    with pytest.raises(gemini.GeminiUnavailableError):
        _call()
    assert len(calls) == 2


def test_does_not_retry_client_error(monkeypatch):
    calls = _fake_post(monkeypatch, [403, 200])
    with pytest.raises(gemini.GeminiResponseError):
        _call()
    assert len(calls) == 1
