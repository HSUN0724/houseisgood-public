"""從 TDX 匯入新北市公車站牌到 `app.bus_stops`。

`refresh_transit` 讀 `app.bus_stops` 算每間房源最近的公車站，所以匯入後
591 與房東的新北房源就有公車距離與站名。

用法（在 wow_site/ 下）：
    uv run python scripts/import_bus_stops.py --dry-run   # 只抓取、印筆數
    uv run python scripts/import_bus_stops.py             # 7 天內已同步就跳過
    uv run python scripts/import_bus_stops.py --force     # 強制重抓

TDX 一次回應約 14 MB，站牌變動很少，所以 `sync_591.py all` 每 7 天才抓一次。
"""

import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.config.settings import settings
from backend.persistence.db.session import SessionLocal

TOKEN_URL = (
    "https://tdx.transportdata.tw/auth/realms/TDXConnect/protocol/openid-connect/token"
)
STOP_URL = "https://tdx.transportdata.tw/api/basic/v2/Bus/Stop/City/{city}"
CITY = "NewTaipei"
MIN_STOPS = 1_000
REFRESH_AFTER_DAYS = 7

INSERT_STOP = text(
    """
    insert into app.bus_stops (
        stop_uid, stop_id, city, name, name_en, address,
        latitude, longitude, bearing, station_id, source_updated_at
    ) values (
        :stop_uid, :stop_id, :city, :name, :name_en, :address,
        :latitude, :longitude, :bearing, :station_id, :source_updated_at
    )
    """
)


def _timestamp(value):
    try:
        return datetime.fromisoformat(value) if value else None
    except (TypeError, ValueError):
        return None


def rows_from_stops(stops: list[dict]) -> list[dict]:
    """TDX 站牌 → `app.bus_stops` 的欄位；資料不完整的一律跳過。"""
    rows = []
    for stop in stops:
        position = stop.get("StopPosition") or {}
        name = (stop.get("StopName") or {}).get("Zh_tw")
        latitude = position.get("PositionLat")
        longitude = position.get("PositionLon")
        stop_uid = stop.get("StopUID")
        if not (stop_uid and name and latitude is not None and longitude is not None):
            continue
        rows.append(
            {
                "stop_uid": stop_uid,
                "stop_id": stop.get("StopID"),
                "city": stop.get("City") or CITY,
                "name": name,
                "name_en": (stop.get("StopName") or {}).get("En"),
                "address": stop.get("StopAddress"),
                "latitude": float(latitude),
                "longitude": float(longitude),
                "bearing": stop.get("Bearing"),
                "station_id": stop.get("StationID"),
                "source_updated_at": _timestamp(stop.get("UpdateTime")),
            }
        )
    return rows


def needs_refresh(
    last_synced: datetime | None, now: datetime | None = None, days: int = REFRESH_AFTER_DAYS
) -> bool:
    if last_synced is None:
        return True
    return last_synced < (now or datetime.now(timezone.utc)) - timedelta(days=days)


def fetch_stops() -> list[dict]:
    client_id = settings.tdx_client_id
    client_secret = settings.tdx_client_secret.get_secret_value()
    if not client_id or not client_secret:
        raise SystemExit("[bus] 尚未設定 TDX_CLIENTID／TDX_SECRET，跳過匯入。")
    token = requests.post(
        TOKEN_URL,
        data={
            "grant_type": "client_credentials",
            "client_id": client_id,
            "client_secret": client_secret,
        },
        timeout=30,
    )
    token.raise_for_status()
    response = requests.get(
        STOP_URL.format(city=CITY),
        params={"$format": "JSON"},
        headers={"authorization": f"Bearer {token.json()['access_token']}"},
        timeout=180,
    )
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, list):
        raise SystemExit("[bus] TDX 回應格式不是站牌陣列，保留舊資料。")
    return rows_from_stops(payload)


def last_synced(session) -> datetime | None:
    return session.execute(
        text("select max(synced_at) from app.bus_stops where city = :city"),
        {"city": CITY},
    ).scalar()


def replace_stops(session, rows: list[dict]) -> None:
    # 先刪再插：TDX 下架的站牌才不會留在資料庫。
    session.execute(
        text("delete from app.bus_stops where city = :city"), {"city": CITY}
    )
    for start in range(0, len(rows), 5_000):
        session.execute(INSERT_STOP, rows[start : start + 5_000])
    session.commit()


def main() -> None:
    parser = argparse.ArgumentParser(description="匯入新北市公車站牌")
    parser.add_argument("--force", action="store_true", help="忽略 7 天內已同步")
    parser.add_argument("--dry-run", action="store_true", help="只抓取，不寫資料庫")
    args = parser.parse_args()

    with SessionLocal() as session:
        if not args.force and not needs_refresh(last_synced(session)):
            print(f"[bus] {CITY} {REFRESH_AFTER_DAYS} 天內已同步，跳過（--force 可重抓）")
            return

    rows = fetch_stops()
    if len(rows) < MIN_STOPS:
        raise SystemExit(f"[bus] TDX 只回 {len(rows)} 筆，疑似異常，保留舊資料。")
    print(f"[bus] {CITY} 取得 {len(rows)} 筆站牌")
    if args.dry_run:
        return

    with SessionLocal() as session:
        replace_stops(session, rows)
    print(f"[bus] 已更新 app.bus_stops 的 {CITY} 站牌")


if __name__ == "__main__":
    main()
