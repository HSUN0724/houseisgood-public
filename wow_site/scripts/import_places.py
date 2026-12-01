"""把自架 Nominatim 的 OSM POI 匯入 `wow.place`。

AI 助手回答「靠近麥當勞」「附近有便利商店」時，需要的不只是文字關鍵字，
而是實際的點位與距離。全台灣的 OSM 圖資已經 import 在
`scripts/nominatim.yml` 的 volume 裡，這裡只把它複製成網站查詢用的小表，
不需要 Google Places，也不需要在請求當下開容器。

用法（在 wow_site/ 下）：
    uv run python -m scripts.import_places

`sync_591 all` 的 geocode 步驟會順便呼叫 `refresh()`，不會另外啟停容器。
"""

from __future__ import annotations

import csv
import io
import subprocess
import sys
import time
from pathlib import Path

from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.models.house import MrtStation
from backend.persistence.db.session import SessionLocal
from backend.repositories.place_repository import PlaceRepository

CONTAINER = "rental-nominatim"
COMPOSE = Path(__file__).with_name("nominatim.yml")
READY_TIMEOUT = 120

# 雙北（含邊界生活圈）；房源在行政區邊界時也找得到對面的店。
BBOX = (121.20, 24.60, 122.05, 25.35)

# OSM 的 class:type → 給模型與使用者比對的中文別名。店家名稱本身也會一起比對，
# 所以「麥當勞」「全聯」不必列在這裡。
TYPE_LABELS = {
    "shop:convenience": "便利商店 超商 便利超商 小七",
    "shop:supermarket": "超市 超級市場 量販店",
    "shop:mall": "百貨公司 購物中心 商場",
    "shop:department_store": "百貨公司 購物中心 商場",
    "shop:bakery": "麵包店 烘焙",
    "shop:chemist": "藥妝 藥局",
    "shop:books": "書店",
    "shop:hardware": "五金行",
    "amenity:fast_food": "速食 速食店",
    "amenity:restaurant": "餐廳",
    "amenity:cafe": "咖啡 咖啡廳 咖啡店",
    "amenity:pharmacy": "藥局 藥房 藥妝",
    "amenity:hospital": "醫院",
    "amenity:clinic": "診所",
    "amenity:dentist": "牙醫",
    "amenity:bank": "銀行",
    "amenity:post_office": "郵局",
    "amenity:marketplace": "市場 菜市場 夜市",
    "amenity:school": "學校",
    "amenity:university": "大學",
    "amenity:library": "圖書館",
    "amenity:parking": "停車場",
    "amenity:fuel": "加油站",
    "amenity:police": "警察局",
    "amenity:fire_station": "消防隊",
    "amenity:cinema": "電影院",
    "amenity:theatre": "劇院",
    "amenity:community_centre": "活動中心",
    "leisure:park": "公園",
    "leisure:fitness_centre": "健身房 健身中心",
    "leisure:sports_centre": "運動中心",
    "leisure:playground": "遊樂場",
    "tourism:hotel": "飯店 旅館",
    "railway:station": "車站 火車站",
    "railway:subway_entrance": "捷運站出口 捷運出口",
    "highway:bus_stop": "公車站 公車",
}

# 對租屋沒有意義、又會讓「附近有」的查詢冒出雜訊的類型。
EXCLUDED_TYPES = (
    "bench",
    "toilets",
    "waste_basket",
    "drinking_water",
    "shelter",
    "post_box",
    "bicycle_parking",
    "motorcycle_parking",
    "bicycle_rental",
    "parcel_locker",
    "vending_machine",
    "atm",
    "clock",
    "telephone",
    "recycling",
    "fountain",
    "fire_hydrant",
)


def _copy_sql() -> str:
    west, south, east, north = BBOX
    excluded = ", ".join(f"'{value}'" for value in EXCLUDED_TYPES)
    return f"""
        COPY (
            SELECT
                coalesce(nullif(name->'name', ''), nullif(name->'brand', '')) AS name,
                coalesce(name->'brand', '') AS brand,
                class || ':' || type AS kind,
                round(ST_Y(ST_PointOnSurface(geometry))::numeric, 6) AS latitude,
                round(ST_X(ST_PointOnSurface(geometry))::numeric, 6) AS longitude
            FROM place
            WHERE (
                    class IN ('amenity', 'shop', 'leisure', 'tourism', 'office', 'railway')
                    OR (class = 'highway' AND type = 'bus_stop')
                  )
              AND (name ? 'name' OR name ? 'brand')
              AND type NOT IN ({excluded})
              AND geometry && ST_MakeEnvelope({west}, {south}, {east}, {north}, 4326)
        ) TO STDOUT WITH (FORMAT csv)
    """


def _fetch_osm_rows() -> list[dict]:
    """從執行中的 Nominatim 容器匯出 POI；呼叫前容器必須已就緒。"""
    result = subprocess.run(
        ["docker", "exec", "-u", "postgres", CONTAINER, "psql", "-q", "-d", "nominatim", "-c", _copy_sql()],
        capture_output=True,
        encoding="utf-8",
        check=True,
    )
    rows: list[dict] = []
    for name, brand, kind, latitude, longitude in csv.reader(io.StringIO(result.stdout)):
        if not name or not latitude or not longitude:
            continue
        label = TYPE_LABELS.get(kind, "")
        rows.append(
            {
                "name": name,
                "brand": brand or None,
                "kind": kind,
                "label": label,
                "search_text": " ".join(item for item in (name, brand, label, kind) if item),
                "latitude": float(latitude),
                "longitude": float(longitude),
            }
        )
    return rows


def _mrt_rows(session) -> list[dict]:
    """捷運站用站點表，避免把台鐵車站也標成捷運站。"""
    return [
        {
            "name": station.name_zh,
            "brand": None,
            "kind": "railway:mrt",
            "label": "捷運站 地鐵站",
            "search_text": f"{station.name_zh} 捷運站 地鐵站 railway:mrt",
            "latitude": station.latitude,
            "longitude": station.longitude,
        }
        for station in session.scalars(select(MrtStation))
    ]


def _dedupe(rows: list[dict]) -> list[dict]:
    """OSM 常見 node 與 polygon 重複描述同一間店，保留一筆即可。"""
    seen: set[tuple[str, float, float]] = set()
    unique: list[dict] = []
    for row in rows:
        key = (row["name"], round(row["latitude"], 5), round(row["longitude"], 5))
        if key in seen:
            continue
        seen.add(key)
        unique.append(row)
    return unique


def refresh(session) -> int:
    rows = _dedupe(_fetch_osm_rows() + _mrt_rows(session))
    return PlaceRepository(session).replace_all(rows)


def _compose(*args: str) -> int:
    try:
        result = subprocess.run(
            ["docker", "compose", "-f", str(COMPOSE), *args],
            capture_output=True,
            text=True,
        )
    except OSError as error:
        print(f"[places] docker 叫不動：{error}")
        return 1
    if result.returncode != 0:
        print(f"[places] docker compose {' '.join(args)} 失敗：{result.stderr.strip()}")
    return result.returncode


def _wait_ready() -> bool:
    deadline = time.monotonic() + READY_TIMEOUT
    while time.monotonic() < deadline:
        result = subprocess.run(
            ["docker", "exec", CONTAINER, "pg_isready", "-q"],
            capture_output=True,
        )
        if result.returncode == 0:
            return True
        time.sleep(2)
    return False


def main() -> None:
    if _compose("up", "-d") != 0:
        raise SystemExit("[places] Nominatim 起不來，中止。")
    try:
        if not _wait_ready():
            raise SystemExit("[places] Nominatim 沒有在時限內就緒。")
        with SessionLocal() as session:
            print(f"[places] 已寫入 {refresh(session)} 筆 POI")
    finally:
        _compose("stop")


if __name__ == "__main__":
    main()
