"""把 NIMBY 資料夾的雙北開放資料轉成前端用的 JSON。

用法（從 wow_site 目錄執行）：
    python scripts/build_nimby.py "C:/Users/49/Desktop/aipe_latetern/NIMBY"

資料夾分工：
* `imported/`：臺北市既有資料（加油站、消防、殯葬、廢棄物、宗教）
* `geocoded/`：已有座標的新資料（新北消防、臺北醫院、`geocode_nimby.py` 的輸出）
* `raw/`：沒有座標的原始資料，先跑 `scripts/geocode_nimby.py` 再執行本腳本

- 加油站與消防分隊的座標是 TWD97（EPSG:3826），會轉成 WGS84。
- 焚化廠的臺北市 3 座用資料大平臺座標；新北 3 座由 `geocode_nimby.py` 定位。
- 宗教團體預設讀取 NIMBY 資料夾上層的「臺北市已立案宗教團體點位資料.csv」。
- 輸出：frontend/data/nimby.json
"""

from __future__ import annotations

import csv
import io
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "frontend" / "data" / "nimby.json"
DEFAULT_SOURCE = Path(r"C:\Users\49\Desktop\aipe_latetern\NIMBY")

# 臺北市資料大平臺：臺北市市立焚化廠位置
INCINERATORS = [
    ("內湖垃圾焚化廠", "臺北市內湖區安康路290號", 25.062766, 121.603567),
    ("木柵垃圾焚化廠", "臺北市文山區木柵路五段53號", 25.005823, 121.587653),
    ("北投垃圾焚化廠", "臺北市北投區洲美街271號", 25.108094, 121.500444),
]

RELIGION_FILENAME = "臺北市已立案宗教團體點位資料.csv"
# 已廢止、解散或改隸其他縣市的名稱不再算目前的點位。
INACTIVE_MARKERS = ("廢止", "解散", "改隸", "移轉")

POSTAL_CODE = re.compile(r"^\d{3,6}")
# 雙北含邊界生活圈。
BBOX = (121.20, 24.60, 122.05, 25.35)


def read_csv(path: Path) -> list[dict[str, str]]:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "big5"):
        try:
            return list(csv.DictReader(io.StringIO(raw.decode(encoding))))
        except UnicodeDecodeError:
            continue
    raise SystemExit(f"無法解碼 {path}（試過 UTF-8 與 Big5）")


def find_file(directory: Path, keyword: str) -> Path:
    for path in sorted(directory.glob("*.csv")):
        if keyword in path.name:
            return path
    raise FileNotFoundError(f"找不到包含「{keyword}」的 CSV（{directory}）")


def clean_address(value: str | None) -> str:
    text = (value or "").strip().replace("\r", " ").replace("\n", " ")
    text = re.sub(r"\s+", " ", text)
    return POSTAL_CODE.sub("", text).strip()


def twd97_to_wgs84(x: float, y: float) -> tuple[float, float]:
    """TWD97 / TM2 zone 121（EPSG:3826）→ WGS84（EPSG:4326）。"""
    a = 6378137.0
    b = 6356752.314245
    lon0 = math.radians(121)
    k0 = 0.9999
    false_easting = 250000.0
    e = math.sqrt(1 - (b / a) ** 2)

    x = x - false_easting
    m = y / k0
    mu = m / (
        a * (1 - e**2 / 4 - 3 * e**4 / 64 - 5 * e**6 / 256)
    )
    e1 = (1 - math.sqrt(1 - e**2)) / (1 + math.sqrt(1 - e**2))
    j1 = 3 * e1 / 2 - 27 * e1**3 / 32
    j2 = 21 * e1**2 / 16 - 55 * e1**4 / 32
    j3 = 151 * e1**3 / 96
    j4 = 1097 * e1**4 / 512
    fp = (
        mu
        + j1 * math.sin(2 * mu)
        + j2 * math.sin(4 * mu)
        + j3 * math.sin(6 * mu)
        + j4 * math.sin(8 * mu)
    )

    e2 = (e * a / b) ** 2
    c1 = (e2 * math.cos(fp)) ** 2
    t1 = math.tan(fp) ** 2
    r1 = a * (1 - e**2) / (1 - (e * math.sin(fp)) ** 2) ** 1.5
    n1 = a / math.sqrt(1 - (e * math.sin(fp)) ** 2)
    d = x / (n1 * k0)

    lat = fp - (n1 * math.tan(fp) / r1) * (
        d**2 / 2
        - (5 + 3 * t1 + 10 * c1 - 4 * c1**2 - 9 * e2) * d**4 / 24
        + (61 + 90 * t1 + 298 * c1 + 45 * t1**2 - 252 * e2 - 3 * c1**2)
        * d**6
        / 720
    )
    lon = lon0 + (
        d
        - (1 + 2 * t1 + c1) * d**3 / 6
        + (5 - 2 * c1 + 28 * t1 - 3 * c1**2 + 8 * e2 + 24 * t1**2)
        * d**5
        / 120
    ) / math.cos(fp)
    return math.degrees(lat), math.degrees(lon)


def in_service_area(lat: float, lng: float) -> bool:
    return BBOX[1] <= lat <= BBOX[3] and BBOX[0] <= lng <= BBOX[2]


def main() -> None:
    source = Path(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_SOURCE)
    religion_path = Path(sys.argv[2]) if len(sys.argv) > 2 else source.parent / RELIGION_FILENAME
    imported = source / "imported"
    geocoded = source / "geocoded"
    points_path = geocoded / "nimby_points.csv"
    if not points_path.exists():
        raise SystemExit(f"找不到 {points_path}，請先跑 scripts/geocode_nimby.py")

    records: list[dict] = []
    seen: set[tuple[str, str, float, float]] = set()
    skipped = 0

    def add(
        category: str,
        key: str,
        name: str,
        subtype: str,
        address: str,
        lat: float,
        lng: float,
    ) -> None:
        nonlocal skipped
        if not in_service_area(lat, lng):
            skipped += 1
            print(f"  ! 略過超出雙北範圍：{name} ({lat}, {lng})")
            return
        marker = (category, name.strip(), round(lat, 6), round(lng, 6))
        if marker in seen:
            skipped += 1
            return
        seen.add(marker)
        records.append(
            {
                "id": f"nimby-{category}-{key}",
                "category": category,
                "name": name.strip(),
                "subtype": subtype.strip(),
                "address": clean_address(address),
                "lat": round(lat, 6),
                "lng": round(lng, 6),
            }
        )

    # ---- 臺北市既有資料（imported/）----
    for index, row in enumerate(read_csv(find_file(imported, "加油站")), 1):
        lat, lng = twd97_to_wgs84(float(row["ADDR_X"]), float(row["ADDR_Y"]))
        add(
            "gas_station",
            str(index),
            row["S_NAME"] or row["NAME"],
            row["NAME"],
            f"臺北市{row['CITYZONE']}{row['ADDRESS']}",
            lat,
            lng,
        )

    for index, row in enumerate(read_csv(find_file(imported, "消防局")), 1):
        # 欄位名稱寫「經度/緯度」，實際上是 TWD97 的 X/Y。
        lat, lng = twd97_to_wgs84(float(row["經度"]), float(row["緯度"]))
        add(
            "fire_station",
            str(index),
            row["分隊名稱"],
            "消防分隊",
            row["地址"],
            lat,
            lng,
        )

    for index, row in enumerate(read_csv(find_file(imported, "殯儀館")), 1):
        name = row["name"]
        subtype = "納骨塔" if ("靈骨" in name or "塔" in name) else "殯儀館"
        add(
            "funeral",
            f"hall-{index}",
            name,
            subtype,
            row["address"],
            float(row["latitude"]),
            float(row["longitude"]),
        )

    for index, row in enumerate(read_csv(find_file(imported, "火葬")), 1):
        lat_text, lng_text = [
            part.strip() for part in row["座標資訊"].replace("，", ",").split(",")
        ]
        add(
            "funeral",
            f"crematorium-{index}",
            row["設施名稱"],
            "火葬場",
            row["設施地址"],
            float(lat_text),
            float(lng_text),
        )

    for index, row in enumerate(read_csv(find_file(imported, "公墓")), 1):
        add(
            "funeral",
            f"cemetery-{index}",
            row["墓區名稱"],
            row["類型"] or "公墓",
            row["墓區位置"],
            float(row["緯度"]),
            float(row["經度"]),
        )

    for index, row in enumerate(read_csv(find_file(imported, "廢棄物")), 1):
        add(
            "waste",
            str(index),
            row["名稱"],
            "廢棄物處理場",
            row["地址"],
            float(row["緯度"]),
            float(row["經度"]),
        )

    for index, (name, address, lat, lng) in enumerate(INCINERATORS, 1):
        add("incinerator", str(index), name, "焚化廠", address, lat, lng)

    if religion_path.exists():
        seen_religion: set[tuple[str, float, float]] = set()
        for index, row in enumerate(read_csv(religion_path), 1):
            name = row["寺廟名稱"].strip()
            if any(marker in name for marker in INACTIVE_MARKERS):
                skipped += 1
                continue
            lat, lng = twd97_to_wgs84(float(row["X座標"]), float(row["Y座標"]))
            marker = (name, round(lat, 6), round(lng, 6))
            if marker in seen_religion:
                skipped += 1
                continue
            seen_religion.add(marker)
            add(
                "religion",
                str(index),
                name,
                row.get("教別", "").strip() or "宗教團體",
                f"臺北市{row.get('行政區', '')}{row.get('里', '')}{row.get('地址', '')}",
                lat,
                lng,
            )
    else:
        print(f"  ! 找不到宗教團體資料：{religion_path}")

    # ---- 新北／醫院：已有座標的檔案（geocoded/）----
    for index, row in enumerate(read_csv(geocoded / "新北市消防據點.csv"), 1):
        add(
            "fire_station",
            f"nwt-{index}",
            row["firestrongholds"],
            "消防據點",
            row["address"],
            float(row["coordinatelatitude"]),
            float(row["coordinatelongitude"]),
        )

    for index, row in enumerate(read_csv(geocoded / "臺北市公私立醫院-114.12.csv"), 1):
        add(
            "hospital",
            f"tpe-{index}",
            row["機構名稱"],
            "醫院",
            row["地址"],
            float(row["緯度"]),
            float(row["經度"]),
        )

    # ---- geocode_nimby.py 產生的點位（新北）----
    for row in read_csv(points_path):
        add(
            row["category"],
            row["key"],
            row["name"],
            row["subtype"],
            row["address"],
            float(row["latitude"]),
            float(row["longitude"]),
        )

    records.sort(key=lambda item: (item["category"], item["name"]))
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    counts: dict[str, int] = {}
    for item in records:
        counts[item["category"]] = counts.get(item["category"], 0) + 1
    print(f"寫入 {OUTPUT}：{len(records)} 筆（略過 {skipped} 筆）")
    for category, count in sorted(counts.items()):
        print(f"  {category}: {count}")


if __name__ == "__main__":
    main()
