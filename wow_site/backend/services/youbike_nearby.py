"""YouBike 站點轉成附近查詢用的 POI。

只取名稱與座標；可借／可還數量由前端既有的 `/api/youbike` 使用，不在這裡處理。
外部服務失敗時由呼叫端決定要顯示「資料暫時無法取得」。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from backend.services import youbike_service

YOU_BIKE_ALIASES = {
    "youbike",
    "youbike2.0",
    "ubike",
    "u-bike",
    "微笑單車",
    "公共自行車",
    "公共腳踏車",
}
_STATION_PREFIX = re.compile(r"^YouBike2\.0E?_", re.IGNORECASE)


@dataclass(frozen=True)
class YouBikePlace:
    id: str
    name: str
    brand: str | None
    label: str
    kind: str
    latitude: float
    longitude: float


def is_youbike(keyword: str) -> bool:
    normalized = keyword.strip().lower().replace(" ", "")
    return (
        normalized in YOU_BIKE_ALIASES
        or "youbike" in normalized
        or "ubike" in normalized
        or "u-bike" in normalized
    )


def _station_name(value: str) -> str:
    return _STATION_PREFIX.sub("", value).strip() or value.strip()


def places() -> list[YouBikePlace]:
    """目前可用站點；來源失敗時丟 RuntimeError，由呼叫端轉成錯誤訊息。"""
    result = []
    for station in youbike_service.get_stations():
        name = _station_name(str(station.get("sna") or ""))
        try:
            latitude = float(station["latitude"])
            longitude = float(station["longitude"])
        except (KeyError, TypeError, ValueError):
            continue
        if not name:
            continue
        station_id = str(station.get("sno") or f"{latitude},{longitude}")
        result.append(
            YouBikePlace(
                id=f"youbike-{station_id}",
                name=name,
                brand=None,
                label="YouBike",
                kind="youbike",
                latitude=latitude,
                longitude=longitude,
            )
        )
    return result
