"""把 `frontend/data/nimby.json` 寫進 `wow.nimby`（整表替換）。

流程：
    NIMBY/raw → geocode_nimby.py → build_nimby.py → load_nimby.py → wow.nimby

用法（在 wow_site/ 下，先 `alembic upgrade head`）：
    uv run python scripts/load_nimby.py --dry-run
    uv run python scripts/load_nimby.py
"""

import argparse
import json
import sys
from pathlib import Path

from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.persistence.db.session import SessionLocal

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = ROOT / "frontend" / "data" / "nimby.json"
CATEGORIES = {
    "gas_station",
    "funeral",
    "incinerator",
    "waste",
    "fire_station",
    "religion",
    "hospital",
}
# 雙北含邊界生活圈；寫進 DB 前先擋掉明顯錯誤的座標。
BBOX = (121.20, 24.60, 122.05, 25.35)

INSERT = text(
    """
    insert into wow.nimby (
        id, category, name, subtype, address, latitude, longitude, location
    ) values (
        :id, :category, :name, :subtype, :address, :latitude, :longitude,
        ST_SetSRID(ST_MakePoint(:longitude, :latitude), 4326)::geography
    )
    """
)


def rows_from_json(data) -> list[dict]:
    if not isinstance(data, list) or not data:
        raise SystemExit("[nimby] JSON 不是非空陣列")
    rows: list[dict] = []
    seen: set[str] = set()
    for entry in data:
        site_id = str(entry.get("id") or "")
        category = str(entry.get("category") or "")
        if not site_id or site_id in seen:
            raise SystemExit(f"[nimby] id 缺少或重複：{site_id!r}")
        if category not in CATEGORIES:
            raise SystemExit(f"[nimby] 未知分類：{category!r}（{site_id}）")
        try:
            latitude = float(entry["lat"])
            longitude = float(entry["lng"])
        except (KeyError, TypeError, ValueError) as error:
            raise SystemExit(f"[nimby] 座標無效：{site_id}（{error}）") from error
        if not (BBOX[1] <= latitude <= BBOX[3] and BBOX[0] <= longitude <= BBOX[2]):
            raise SystemExit(f"[nimby] 座標超出雙北：{site_id} ({latitude}, {longitude})")
        seen.add(site_id)
        rows.append(
            {
                "id": site_id,
                "category": category,
                "name": str(entry.get("name") or ""),
                "subtype": str(entry.get("subtype") or ""),
                "address": str(entry.get("address") or ""),
                "latitude": latitude,
                "longitude": longitude,
            }
        )
    return rows


def replace_all(session, rows: list[dict]) -> None:
    extension_schema = session.execute(
        text(
            """
            select n.nspname
            from pg_extension e
            join pg_namespace n on n.oid = e.extnamespace
            where e.extname = 'postgis'
            """
        )
    ).scalar()
    search_path = "wow, public"
    if extension_schema:
        search_path += ', "' + extension_schema.replace('"', '""') + '"'
    session.execute(text(f"set local search_path to {search_path}"))
    session.execute(text("delete from wow.nimby"))
    for start in range(0, len(rows), 2_000):
        session.execute(INSERT, rows[start : start + 2_000])
    session.commit()


def main() -> None:
    parser = argparse.ArgumentParser(description="匯入嫌惡設施到 wow.nimby")
    parser.add_argument("--source", default=str(DEFAULT_SOURCE), help="nimby.json 路徑")
    parser.add_argument("--dry-run", action="store_true", help="只驗證，不寫資料庫")
    args = parser.parse_args()

    data = json.loads(Path(args.source).read_text(encoding="utf-8"))
    rows = rows_from_json(data)
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["category"]] = counts.get(row["category"], 0) + 1
    print(f"[nimby] {len(rows)} 筆：{counts}")
    if args.dry_run:
        return

    with SessionLocal() as session:
        replace_all(session, rows)
    print("[nimby] 已寫入 wow.nimby")


if __name__ == "__main__":
    main()
