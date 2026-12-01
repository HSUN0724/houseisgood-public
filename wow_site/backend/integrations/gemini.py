"""Gemini 呼叫。

只負責 HTTP 與回應解析，不涉及搜尋或對話儲存；錯誤轉成 integration 例外，
由 service 決定要回 502 或 503。
"""

from __future__ import annotations

import logging

import httpx

logger = logging.getLogger(__name__)

GEMINI_ENDPOINT = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)


RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})


class GeminiUnavailableError(Exception):
    """未設定金鑰，或連線失敗。"""


class GeminiResponseError(Exception):
    """Gemini 回應錯誤（額度、模型名稱、內容被拒等）。"""


def generate(
    *,
    api_key: str,
    model: str,
    system_instruction: str,
    contents: list[dict],
    tools: list[dict] | None = None,
    timeout: float = 20.0,
    attempts: int = 2,
) -> dict:
    if not api_key:
        raise GeminiUnavailableError("GEMINI_API_KEY 未設定")

    payload: dict = {
        "systemInstruction": {"parts": [{"text": system_instruction}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.2},
    }
    if tools:
        payload["tools"] = [{"functionDeclarations": tools}]
        payload["toolConfig"] = {"functionCallingConfig": {"mode": "AUTO"}}

    # Gemini 偶有單次呼叫卡住數十秒（平常 1～2 秒），與其等滿一次長 timeout，
    # 不如縮短 timeout 重試一次；只重試逾時、連線失敗與暫時性狀態碼。
    for attempt in range(1, attempts + 1):
        try:
            response = httpx.post(
                GEMINI_ENDPOINT.format(model=model),
                params={"key": api_key},
                json=payload,
                timeout=timeout,
            )
        except httpx.HTTPError as error:
            if attempt < attempts:
                logger.warning("gemini.retry attempt=%s error=%r", attempt, error)
                continue
            raise GeminiUnavailableError(str(error)) from error
        if response.status_code in RETRYABLE_STATUS and attempt < attempts:
            logger.warning("gemini.retry attempt=%s status=%s", attempt, response.status_code)
            continue
        break

    if response.status_code >= 400:
        logger.warning(
            "gemini.error status=%s body=%s", response.status_code, response.text[:400]
        )
        if response.status_code in (401, 403, 429):
            raise GeminiResponseError(f"LLM 服務錯誤：{response.status_code}")
        raise GeminiResponseError(f"LLM 服務錯誤：{response.status_code}")

    return response.json()
