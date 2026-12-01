"""YouBike 即時站點：臺北市與新北市開放資料。

前端每 5 分鐘（或使用者手動）呼叫 `GET /api/youbike`，這裡把兩個來源合併成
同一種欄位並快取 60 秒，避免每次請求都打外部服務。兩邊都不需要金鑰；新北市
來源每 5 分鐘更新一次。
"""

from __future__ import annotations

import logging
import threading
import time

import requests

logger = logging.getLogger(__name__)

TAIPEI_URL = (
    "https://tcgbusfs.blob.core.windows.net/dotapp/youbike/v2/youbike_immediate.json"
)
# 預設只回 30 筆，一定要帶 size；站點目前約 1,600 筆。
NTPC_URL = (
    "https://data.ntpc.gov.tw/api/datasets/"
    "010e5b15-3823-4b20-b401-b1cf000550c5/json?page=0&size=5000"
)
CACHE_SECONDS = 60
REQUEST_TIMEOUT = 20

_lock = threading.Lock()
_cache: tuple[float, list[dict]] | None = None


def _parse_time(value) -> str | None:
    """來源時間轉成帶時區的 ISO 字串；臺北是 `YYYY-MM-DD HH:MM:SS`，新北是 `YYYYMMDDTHHMMSS`。"""
    if not value:
        return None
    text = str(value).strip().replace(" ", "T")
    if len(text) == 15 and text[8] == "T":
        return (
            f"{text[:4]}-{text[4:6]}-{text[6:8]}T"
            f"{text[9:11]}:{text[11:13]}:{text[13:15]}+08:00"
        )
    if text.endswith("Z") or "+" in text[10:]:
        return text
    return f"{text}+08:00"


def _integer(value) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0


def _coordinate(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def normalize_taipei(rows: list[dict]) -> list[dict]:
    stations = []
    for row in rows:
        if str(row.get("act", "1")) != "1":
            continue
        latitude = _coordinate(row.get("latitude"))
        longitude = _coordinate(row.get("longitude"))
        name = str(row.get("sna") or "").strip()
        if not name or latitude is None or longitude is None:
            continue
        stations.append(
            {
                "sno": str(row.get("sno") or ""),
                "sna": name,
                "latitude": latitude,
                "longitude": longitude,
                "available_rent_bikes": _integer(row.get("available_rent_bikes")),
                "available_return_bikes": _integer(row.get("available_return_bikes")),
                "act": "1",
                "srcUpdateTime": _parse_time(
                    row.get("srcUpdateTime") or row.get("updateTime")
                ),
                "city": "Taipei",
            }
        )
    return stations


def normalize_new_taipei(rows: list[dict]) -> list[dict]:
    stations = []
    for row in rows:
        if str(row.get("act", "1")) != "1":
            continue
        latitude = _coordinate(row.get("lat"))
        longitude = _coordinate(row.get("lng"))
        name = str(row.get("sna") or "").strip()
        if not name or latitude is None or longitude is None:
            continue
        stations.append(
            {
                "sno": str(row.get("sno") or ""),
                "sna": name,
                "latitude": latitude,
                "longitude": longitude,
                "available_rent_bikes": _integer(row.get("sbi_quantity")),
                "available_return_bikes": _integer(row.get("bemp")),
                "act": "1",
                "srcUpdateTime": _parse_time(row.get("mday")),
                "city": "NewTaipei",
            }
        )
    return stations


def _fetch_json(url: str) -> object:
    response = requests.get(url, params={"$format": "JSON"}, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    return response.json()


def _fetch_taipei() -> list[dict]:
    return normalize_taipei(_fetch_json(TAIPEI_URL))


def _fetch_new_taipei() -> list[dict]:
    return normalize_new_taipei(_fetch_json(NTPC_URL))


def get_stations() -> list[dict]:
    """回傳合併後的站點；任一邊失敗仍回另一邊，兩邊都失敗才拋錯。"""
    global _cache
    with _lock:
        now = time.monotonic()
        if _cache and now - _cache[0] < CACHE_SECONDS:
            return _cache[1]
        rows: list[dict] = []
        for name, fetch in (("台北市", _fetch_taipei), ("新北市", _fetch_new_taipei)):
            try:
                rows.extend(fetch())
            except Exception:  # noqa: BLE001 - 單一來源失敗不影響另一邊
                logger.exception("YouBike %s 資料取得失敗", name)
        if not rows:
            raise RuntimeError("YouBike 資料來源暫時無法使用")
        _cache = (now, rows)
        return rows
