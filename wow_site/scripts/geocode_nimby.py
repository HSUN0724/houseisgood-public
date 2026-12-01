"""把 NIMBY 資料夾中沒有座標的地址轉成經緯度。

來源（相對 NIMBY 資料夾）：
* `geocoded/新北市急救責任醫院.csv`：座標欄位是空的，用地址定位
* `raw/新北市加油站.csv`、`新北市加氣站.csv`、`新北市公墓納骨塔.csv`、`新北市垃圾掩埋場.csv`
* `imported/焚化廠基本資料.csv`：只取新北市的焚化廠

輸出 `geocoded/nimby_points.csv`，`scripts/build_nimby.py` 會讀這份產生前端 JSON。
地址定位用專案自己的 Nominatim（scripts/nominatim.yml），與 `sync_591.py geocode`
相同，結果會寫進 `lateterm.geocoding_cache`，重跑不會重複查詢。

用法（在 wow_site/ 下）：
    uv run python scripts/geocode_nimby.py --dry-run
    uv run python scripts/geocode_nimby.py
"""

import argparse
import csv
import io
import re
import sys
from pathlib import Path

import requests
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.config.settings import settings
from backend.persistence.db.session import SessionLocal
from backend.schemas.search import DISTRICTS, city_of
from scripts import ingest
from scripts.sync_591 import _locate, _nominatim_service

DEFAULT_SOURCE = Path(r"C:\Users\49\Desktop\aipe_latetern\NIMBY")
OUTPUT_NAME = "nimby_points.csv"
FIELDS = (
    "key",
    "category",
    "name",
    "subtype",
    "address",
    "latitude",
    "longitude",
    "precision",
)
# 「新北市秀峰路 85 巷進入，鄰近…」這種描述性位置無法可靠定位，直接略過。
DESCRIPTIVE_MARKERS = ("進入", "交會", "旁", "對面", "附近", "巷內", "底")


def proper_address(address: str) -> bool:
    return "號" in address and not any(marker in address for marker in DESCRIPTIVE_MARKERS)


CITY_PREFIX = re.compile(r"^(?:台北市|臺北市|新北市)")
VILLAGE = re.compile(r"^(.+?[區鄉鎮市])[^路街大道]+?(?:里|村)")
DISTRICT_ROAD = re.compile(r"^(.+?[區鄉鎮市])(.+?(?:段|路|街|大道))")


def extra_queries(address: str) -> list[str]:
    """去掉縣市與里／村之後的查詢；Nominatim 對「新北市三重區三和路」這類組合常查不到。

    回傳的每個查詢都以行政區開頭，呼叫端會檢查回傳地址是否真的包含該路段／地名，
    避免像「玉爐路」被模糊比對到別的點。
    """
    text = CITY_PREFIX.sub("", address.replace("台", "臺").strip())
    text = VILLAGE.sub(r"\1", text)
    queries: list[str] = []
    road = DISTRICT_ROAD.match(text)
    if road:
        queries.append(f"{road.group(1)}{road.group(2)}")
    hamlet = re.sub(r"\d.*$", "", text).strip()
    if hamlet and hamlet not in queries:
        queries.append(hamlet)
    return queries


def name_queries(name: str, district: str) -> list[str]:
    """地址查不到時用設施名稱查；殯葬設施常只登錄公墓名（去掉納骨堂／塔）。"""
    if not name or not district:
        return []
    queries = [name]
    stripped = re.sub(r"納骨(堂|塔)$", "", name).strip()
    if stripped and stripped != name:
        queries.append(f"{district}{stripped}")
    return queries


def locate(address: str, lookup, name: str = ""):
    """先走共用查詢；失敗再試去掉縣市／里村的變體，最後用設施名稱。

    每一種替代查詢都要求結果的地址包含該行政區與查詢的地名，避免模糊比對到別的點。
    """
    hit, precision = _locate(address, lookup)
    if hit is not None:
        return hit, precision

    district = next((item for item in DISTRICTS if item in address), None)
    city = city_of(district)
    if city is None:
        return None, "nominatim"
    city_name = city.replace("台", "臺")

    for query in extra_queries(address):
        result = lookup(query)
        if result is None or result[2] != "matched" or result[0] is None:
            continue
        display = result[3] or ""
        tail = query.removeprefix(district)
        if city_name in display and tail and tail in display:
            return result, "nominatim_street"

    for query in name_queries(name, district):
        result = lookup(query)
        if result is None or result[2] != "matched" or result[0] is None:
            continue
        display = result[3] or ""
        if city_name in display and district in display:
            return result, "nominatim_name"
    return None, "nominatim"


def read_csv(path: Path) -> list[dict[str, str]]:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "big5"):
        try:
            return list(csv.DictReader(io.StringIO(raw.decode(encoding))))
        except UnicodeDecodeError:
            continue
    raise SystemExit(f"無法解碼 {path}（試過 UTF-8 與 Big5）")


def source_rows(root: Path) -> list[dict[str, str]]:
    """回傳待定位的點位；`key` 只用於前端圖層的穩定 id。"""
    items: list[dict[str, str]] = []

    def add(key: str, category: str, name: str, subtype: str, address: str) -> None:
        if not name.strip() or not address.strip():
            return
        items.append(
            {
                "key": key,
                "category": category,
                "name": name.strip(),
                "subtype": subtype,
                "address": address.strip(),
            }
        )

    hospitals = root / "geocoded" / "新北市急救責任醫院.csv"
    for index, row in enumerate(read_csv(hospitals), 1):
        add(
            f"nwt-hospital-{index}",
            "hospital",
            row["hosp_name"],
            "急救責任醫院",
            row["hosp_addr"],
        )

    for index, row in enumerate(read_csv(root / "raw" / "新北市加油站.csv"), 1):
        add(f"nwt-gas-{index}", "gas_station", row["station"], "加油站", row["address"])

    for index, row in enumerate(read_csv(root / "raw" / "新北市加氣站.csv"), 1):
        address = f"新北市{row['town']}{row['address']}"
        add(f"nwt-gas-refill-{index}", "gas_station", row["station"], "加氣站", address)

    for index, row in enumerate(read_csv(root / "raw" / "新北市公墓納骨塔.csv"), 1):
        # `facilityaddress` 已含行政區，不要再補一次。
        address = f"新北市{row['facilityaddress']}"
        if not proper_address(address):
            continue
        add(
            f"nwt-cemetery-{index}",
            "funeral",
            row["facilityname"],
            row["facilityclassification"] or "公墓",
            address,
        )

    for index, row in enumerate(read_csv(root / "raw" / "新北市垃圾掩埋場.csv"), 1):
        add(
            f"nwt-landfill-{index}",
            "waste",
            row["chinesename"],
            "垃圾掩埋場",
            row["address"],
        )

    incinerators = root / "imported" / "焚化廠基本資料.csv"
    new_taipei = [row for row in read_csv(incinerators) if row["budadd"].startswith("新北市")]
    for index, row in enumerate(new_taipei, 1):
        add(
            f"nwt-incinerator-{index}",
            "incinerator",
            row["icnrtname"],
            "焚化廠",
            row["budadd"],
        )

    return items


def make_lookup(session, http: requests.Session):
    """與 `sync_591.geocode` 相同的 cache 與查詢格式。"""
    base = settings.nominatim_url.rstrip("/")

    def lookup(query: str):
        cached = session.execute(
            text(
                """
                select latitude, longitude, status, matched_address
                from lateterm.geocoding_cache
                where provider = 'nominatim' and query_address = :query
                """
            ),
            {"query": query},
        ).first()
        if cached is not None:
            return cached
        response = http.get(
            f"{base}/search",
            params={
                "q": query,
                "format": "jsonv2",
                "limit": 1,
                "countrycodes": "tw",
                "accept-language": "zh-TW",
            },
            timeout=30,
        )
        response.raise_for_status()
        found = response.json()
        first = found[0] if found else None
        status = "matched" if first else "not_found"
        session.execute(
            text(
                """
                insert into lateterm.geocoding_cache
                    (provider, query_address, latitude, longitude, matched_address, status)
                values
                    (:provider, :query, :latitude, :longitude, :matched_address, :status)
                """
            ),
            {
                "provider": "nominatim",
                "query": query,
                "latitude": float(first["lat"]) if first else None,
                "longitude": float(first["lon"]) if first else None,
                "matched_address": first.get("display_name") if first else None,
                "status": status,
            },
        )
        return (
            (
                float(first["lat"]),
                float(first["lon"]),
                status,
                first.get("display_name"),
            )
            if first
            else (None, None, status, None)
        )

    return lookup


def main() -> None:
    parser = argparse.ArgumentParser(description="NIMBY 地址定位")
    parser.add_argument("--source", default=str(DEFAULT_SOURCE), help="NIMBY 資料夾")
    parser.add_argument("--dry-run", action="store_true", help="只列出待定位筆數")
    args = parser.parse_args()

    root = Path(args.source)
    items = source_rows(root)
    counts: dict[str, int] = {}
    for item in items:
        counts[item["category"]] = counts.get(item["category"], 0) + 1
    print(f"[nimby] 待定位 {len(items)} 筆：{counts}")
    if args.dry_run:
        return

    http = requests.Session()
    http.headers.update(ingest.HEADERS)
    results: list[dict[str, str]] = []
    failed: list[dict[str, str]] = []
    with SessionLocal() as session, _nominatim_service(http):
        lookup = make_lookup(session, http)
        for index, item in enumerate(items, 1):
            hit, precision = locate(item["address"], lookup, item["name"])
            if hit is None:
                failed.append(item)
                print(f"  ! 找不到：{item['name']}（{item['address']}）")
                continue
            item.update(
                latitude=hit[0], longitude=hit[1], precision=precision
            )
            results.append(item)
            if index % 10 == 0:
                print(f"[nimby] 進度 {index}/{len(items)}")
        session.commit()

    output = root / "geocoded" / OUTPUT_NAME
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(results)

    print(f"[nimby] 寫入 {output}：{len(results)} 筆（失敗 {len(failed)} 筆）")
    for item in failed:
        print(f"  - {item['category']} {item['name']}：{item['address']}")


if __name__ == "__main__":
    main()
