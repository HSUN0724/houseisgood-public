"""把雙北行政區邊界從 Nominatim 寫進 `wow.district_boundary`（整表替換）。

流程：
    Nominatim place(admin_level=7) → 本腳本 → wow.district_boundary

用法（在 wow_site/ 下，先 `alembic upgrade head`）：
    uv run python scripts/import_district_boundaries.py --dry-run
    uv run python scripts/import_district_boundaries.py

邊界是靜態資料；換 Nominatim 的 PBF 或行政區調整時才需要重跑。
"""

import argparse
import csv
import io
import subprocess
import sys
from pathlib import Path

from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.persistence.db.session import SessionLocal
from backend.schemas.search import DISTRICTS, city_of
from scripts.import_places import CONTAINER, _compose, _wait_ready

NAMES = tuple(DISTRICTS)

# 只取雙北的區級邊界；外縣市同名區（例如基隆的中山區、台中的大安區）
# 用「中心點落在臺北市／新北市」排除。
COPY_SQL = f"""
COPY (
    SELECT d.name->'name' AS name, ST_AsText(d.geometry) AS wkt
    FROM place d
    WHERE d.class = 'boundary' AND d.type = 'administrative'
      AND d.admin_level = '7' AND d.osm_type = 'R'
      AND d.name->'name' IN ({", ".join("'" + n + "'" for n in NAMES)})
      AND EXISTS (
          SELECT 1
          FROM place c
          WHERE c.class = 'boundary' AND c.type = 'administrative'
            AND c.admin_level = '4'
            AND c.name->'name' IN ('臺北市', '新北市')
            AND ST_Contains(c.geometry, ST_PointOnSurface(d.geometry))
      )
    ORDER BY d.name->'name'
) TO STDOUT WITH (FORMAT csv)
"""

INSERT = text(
    """
    insert into wow.district_boundary (name, city, geometry)
    values (
        :name, :city, ST_Multi(ST_GeomFromText(:wkt, 4326))
    )
    """
)


def _fetch() -> list[dict]:
    result = subprocess.run(
        [
            "docker",
            "exec",
            "-u",
            "postgres",
            CONTAINER,
            "psql",
            "-q",
            "-d",
            "nominatim",
            "-c",
            COPY_SQL,
        ],
        capture_output=True,
        encoding="utf-8",
        check=True,
    )
    rows: list[dict] = []
    for name, wkt in csv.reader(io.StringIO(result.stdout)):
        if not name or not wkt:
            continue
        city = city_of(name)
        if city is None:
            raise SystemExit(f"[boundary] 未知行政區：{name}")
        rows.append({"name": name, "city": city, "wkt": wkt})
    return rows


def _validate(rows: list[dict]) -> None:
    names = [row["name"] for row in rows]
    if len(names) != len(set(names)):
        raise SystemExit("[boundary] 邊界資料有重複行政區")
    missing = set(DISTRICTS) - set(names)
    if missing:
        raise SystemExit(f"[boundary] 缺少行政區邊界：{'、'.join(sorted(missing))}")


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
    session.execute(text("delete from wow.district_boundary"))
    session.execute(INSERT, rows)
    session.commit()


def main() -> None:
    parser = argparse.ArgumentParser(description="匯入雙北行政區邊界")
    parser.add_argument("--dry-run", action="store_true", help="只抓取與驗證，不寫資料庫")
    args = parser.parse_args()

    if _compose("up", "-d") != 0:
        raise SystemExit("[boundary] Nominatim 起不來，中止。")
    try:
        if not _wait_ready():
            raise SystemExit("[boundary] Nominatim 沒有在時限內就緒。")
        rows = _fetch()
        _validate(rows)
        print(f"[boundary] {len(rows)} 個行政區")
        if args.dry_run:
            return
        with SessionLocal() as session:
            replace_all(session, rows)
        print("[boundary] 已寫入 wow.district_boundary")
    finally:
        _compose("stop")


if __name__ == "__main__":
    main()
