"""591 定期同步：掃列表、匯入新刊登、驗證下架、上傳圖片、補座標。

---
label: 591 同步
runner: server
timeout_seconds: 14400
estimated_seconds: 1800
default_every_minutes: 60
danger: false
params:
  - name: mode
    label: 執行步驟
    type: choice
    choices: [scan, import-new, verify, images, geocode, all]
    default: scan
  - name: limit
    label: 每步上限
    type: int
    min: 1
    help: 空白 = 不限制
  - name: kinds
    label: 房屋類型
    type: str
    default: "1,2,3,4"
  - name: dry_run
    label: 只印出會做什麼
    type: bool
    default: false
---

注意：這支腳本目前是「位置子命令」介面（`sync_591 all`），後台的批次執行
會傳 `--mode all`。在補上 argv 轉接之前，從後台執行會以 exit 2 失敗
（argparse 在最前面就擋掉，不會動到資料）；手動執行與 `run_sync_591.cmd`
不受影響。

用法（backend/ 底下）：
    python -m scripts.sync_591 all --dry-run     # 只印出會做什麼
    python -m scripts.sync_591 scan              # 掃 4 種 kind 的列表頁
    python -m scripts.sync_591 import-new        # 匯入列表看到但資料庫沒有的刊登
    python -m scripts.sync_591 verify            # 對列表沒看到的刊登打詳情頁，連續 2 次 404 才下架
    python -m scripts.sync_591 images            # 下載 591 圖片並上傳 SeaweedFS
    python -m scripts.sync_591 geocode           # 開 docker Nominatim 補座標，跑完再關掉
    python -m scripts.sync_591 all               # 依序跑上面全部＋家具推論，最後重算交通距離

第一次執行等於一次大型 backfill（約 1 萬筆詳情＋10 萬張圖），可中斷後重跑。
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import subprocess
import sys
import time
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import boto3
import requests
from sqlalchemy import MetaData, Table, func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from backend.config.settings import get_settings
from backend.persistence.db.session import SessionLocal, engine
from backend.schemas.search import DISTRICTS, city_of
from scripts import ingest

settings = get_settings()

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SCAN_FILE = DATA_DIR / "last_scan.json"
REGION_LABELS = {ingest.REGION_TAIPEI: "台北市", ingest.REGION_NEW_TAIPEI: "新北市"}
# 掃到的 active 筆數低於上次的這個比例就中止下架，避免被 591 擋爬時大量誤殺。
MIN_ACTIVE_RATIO = 0.5
NOMINATIM_COMPOSE = Path(__file__).with_name("nominatim.yml")
# 圖資已經在 volume 裡，正常幾秒就起來；等太久多半是在重新 import。
NOMINATIM_STARTUP_TIMEOUT = 180


@lru_cache
def tables() -> dict[str, Table]:
    metadata = MetaData()
    return {
        name: Table(name, metadata, schema="lateterm", autoload_with=engine)
        for name in (
            "listing",
            "source_listings",
            "ml_listing_features",
            "geocoding_cache",
        )
    }


def _sleep(delay: tuple[float, float]) -> None:
    time.sleep(random.uniform(*delay))


def _list_html(http: requests.Session, page: int, kind: int, region: int) -> str:
    response = ingest.request_html(
        http,
        ingest.LIST_URL,
        params={"region": region, "kind": kind, "page": page},
    )
    response.raise_for_status()
    return ingest.decode(response)


def scan(
    session: Session,
    http: requests.Session,
    kinds: tuple[int, ...],
    delay: tuple[float, float],
    dry_run: bool,
    limit: int | None = None,
) -> dict:
    listed = tables()["source_listings"]
    started = datetime.now(timezone.utc)
    active_before = session.scalar(
        select(func.count()).select_from(listed).where(listed.c.is_active.is_(True))
    )
    active_before = int(active_before or 0)

    seen: dict[int, dict] = {}
    per_kind: dict[str, int] = {}
    for region in ingest.REGIONS:
        city = REGION_LABELS.get(region, str(region))
        for kind in kinds:
            html = _list_html(http, 1, kind, region)
            pages = ingest.page_count(ingest.parse_total(html))
            print(f"[scan] {city} kind={kind} 共 {pages} 頁")
            before = len(seen)
            for page in range(1, pages + 1):
                if page > 1:
                    _sleep(delay)
                    html = _list_html(http, page, kind, region)
                rows = ingest.parse_list_page(html)
                if not rows:
                    print(f"[scan] {city} kind={kind} 第 {page} 頁沒有項目，提前結束這個 kind")
                    break
                for row in rows:
                    seen[row["source_listing_id"]] = {**row, "kind": kind}
                if limit and len(seen) >= limit:
                    break
            per_kind[f"{region}-{kind}"] = len(seen) - before
            print(f"[scan] {city} kind={kind} 收集 {per_kind[f'{region}-{kind}']} 筆")
            if limit and len(seen) >= limit:
                print(f"[scan] 已達 --limit {limit}，停止掃描")
                break
        if limit and len(seen) >= limit:
            break

    safe = active_before == 0 or len(seen) >= active_before * MIN_ACTIVE_RATIO
    meta = {
        "started_at": started.isoformat(),
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "seen": len(seen),
        "active_before": active_before,
        "kinds": per_kind,
        "safe": safe,
        "partial": bool(limit),
    }
    print(
        f"[scan] 共看到 {len(seen)} 筆（掃描前 active {active_before} 筆，"
        f"安全門檻 {active_before * MIN_ACTIVE_RATIO:.0f}）"
    )

    if dry_run:
        print("[scan] --dry-run：不寫資料庫")
        return meta
    if not safe and not limit:
        print("[scan] 中止：看到的筆數過少，591 可能正在阻擋。本次不更新資料庫。")
        return meta

    _upsert_seen(session, seen, started)
    _update_rents(session, seen)
    session.commit()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SCAN_FILE.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[scan] 已寫入 last_seen_at，掃描紀錄：{SCAN_FILE}")
    return meta


def _upsert_seen(session: Session, seen: dict[int, dict], seen_at: datetime) -> None:
    listed = tables()["source_listings"]
    rows = [
        {
            "source": "591",
            "source_listing_id": source_listing_id,
            "kind": row["kind"],
            "source_history_date": row["history_date"],
            "first_seen_at": seen_at,
            "last_seen_at": seen_at,
            "is_active": True,
            "delisted_at": None,
            "missing_count": 0,
        }
        for source_listing_id, row in seen.items()
    ]
    for start in range(0, len(rows), 500):
        chunk = rows[start : start + 500]
        stmt = pg_insert(listed).values(chunk)
        stmt = stmt.on_conflict_do_update(
            index_elements=["source", "source_listing_id"],
            set_={
                "kind": stmt.excluded.kind,
                "source_history_date": func.coalesce(
                    stmt.excluded.source_history_date, listed.c.source_history_date
                ),
                "last_seen_at": stmt.excluded.last_seen_at,
                "is_active": True,
                "delisted_at": None,
                "missing_count": 0,
            },
        )
        session.execute(stmt)
    print(f"[scan] 更新 {len(rows)} 筆 source_listings")


def _update_rents(session: Session, seen: dict[int, dict]) -> None:
    listing = tables()["listing"]
    ids = [key for key, row in seen.items() if row.get("rent") is not None]
    if not ids:
        return
    current = dict(
        session.execute(
            select(listing.c.fk_source_listing_id, listing.c.rent).where(
                listing.c.source == "591",
                listing.c.fk_source_listing_id.in_(ids),
            )
        ).all()
    )
    changed = [
        (key, seen[key]["rent"])
        for key in ids
        if current.get(key) != seen[key]["rent"]
    ]
    if not changed:
        return
    result = session.execute(
        text(
            """
            UPDATE lateterm.listing AS l
            SET rent = v.rent
            FROM unnest(
                CAST(:ids AS bigint[]), CAST(:rents AS integer[])
            ) AS v(id, rent)
            WHERE l.source = '591' AND l.fk_source_listing_id = v.id
            """
        ),
        {
            "ids": [key for key, _ in changed],
            "rents": [rent for _, rent in changed],
        },
    )
    print(f"[scan] 更新 {result.rowcount} 筆租金")


def import_new(
    session: Session,
    http: requests.Session,
    limit: int | None,
    delay: tuple[float, float],
    dry_run: bool,
) -> int:
    listing = tables()["listing"]
    listed = tables()["source_listings"]
    ids = session.execute(
        select(listed.c.source_listing_id, listed.c.kind)
        .join(
            listing,
            (listing.c.source == "591")
            & (listing.c.fk_source_listing_id == listed.c.source_listing_id),
            isouter=True,
        )
        .where(listed.c.is_active.is_(True), listing.c.id.is_(None))
        .order_by(listed.c.source_listing_id.desc())
        .limit(limit or 100000)
    ).all()
    print(f"[import-new] 待匯入 {len(ids)} 筆")
    if dry_run:
        return 0

    imported = 0
    for index, (house_id, kind) in enumerate(ids, start=1):
        if index > 1:
            _sleep(delay)
        try:
            response = ingest.request_html(http, f"{ingest.BASE_URL}/{house_id}")
            if response.status_code != 200:
                print(f"[import-new] {house_id} 略過：HTTP {response.status_code}")
                continue
            cleaned = ingest.parse_detail_page(
                ingest.decode(response), house_id, kind or 1
            )
            if cleaned is None:
                print(f"[import-new] {house_id} 略過：詳情頁解析失敗")
                continue
            _write_listing(session, ingest.convert(cleaned))
            session.commit()
        except Exception as error:  # 單筆失敗不該中斷上萬筆的 backfill
            session.rollback()
            print(f"[import-new] {house_id} 失敗，跳過：{type(error).__name__} {error}")
            continue
        imported += 1
        if index % 100 == 0:
            print(f"[import-new] 進度 {index}/{len(ids)}")
    print(f"[import-new] 匯入 {imported} 筆")
    return imported


def _write_listing(session: Session, converted: dict) -> None:
    listing = tables()["listing"]
    listed = tables()["source_listings"]
    feature_table = tables()["ml_listing_features"]
    source_id = session.scalar(
        select(listed.c.id).where(
            listed.c.source == "591",
            listed.c.source_listing_id
            == converted["listing"]["fk_source_listing_id"],
        )
    )
    if source_id is None:
        raise ValueError("source_listings 缺少對應資料，請先跑 scan")

    values = converted["listing"]
    stmt = pg_insert(listing).values(**values)
    stmt = stmt.on_conflict_do_update(
        index_elements=["source", "fk_source_listing_id"],
        set_={
            key: stmt.excluded[key]
            for key in values
            if key not in ("source", "fk_source_listing_id")
        },
    )
    session.execute(stmt)

    features = converted["feature"]
    fstmt = pg_insert(feature_table).values(source_listing_fk=source_id, **features)
    fstmt = fstmt.on_conflict_do_update(
        index_elements=["source_listing_fk"],
        set_={key: fstmt.excluded[key] for key in features},
    )
    session.execute(fstmt)


def _probe(http: requests.Session, house_id: int) -> int:
    """只看狀態碼，不抓 body（一天省幾 GB）。"""
    with http.get(f"{ingest.BASE_URL}/{house_id}", timeout=20, stream=True) as response:
        return response.status_code


def verify(
    session: Session,
    http: requests.Session,
    limit: int | None,
    delay: tuple[float, float],
    dry_run: bool,
    force: bool,
    meta: dict | None = None,
) -> dict:
    meta = meta or _read_scan()
    if meta is None:
        raise SystemExit("找不到掃描紀錄，請先跑 scan")
    # dry-run 不會下架，安全防護只擋真的寫入。
    if not dry_run and not meta.get("safe") and not force:
        raise SystemExit("上次掃描不完整，不執行下架。確認 591 正常後可加 --force。")
    if not dry_run and meta.get("partial") and not force:
        raise SystemExit("上次只掃了部分列表（--limit），不執行下架。確定要跑可加 --force。")

    listed = tables()["source_listings"]
    started = datetime.fromisoformat(meta["started_at"])
    rows = session.execute(
        select(
            listed.c.source_listing_id,
            listed.c.missing_count,
            listed.c.is_active,
        )
        .where(
            listed.c.source == "591",
            listed.c.is_active.is_(True),
            listed.c.last_seen_at < started,
        )
        .order_by(listed.c.last_seen_at)
        .limit(limit or 1_000_000)
    ).all()
    print(f"[verify] 待確認 {len(rows)} 筆")
    if dry_run:
        return {"checked": 0, "delisted": 0}

    checked = delisted = 0
    for index, (house_id, missing_count, is_active) in enumerate(rows, start=1):
        if index > 1:
            _sleep(delay)
        try:
            status_code = _probe(http, house_id)
        except requests.RequestException as error:
            print(f"[verify] {house_id} 連線失敗，維持原狀：{error}")
            continue

        result = ingest.check_result(status_code)
        if result == "unknown":
            print(f"[verify] {house_id} HTTP {status_code}，維持原狀")
            continue

        missing, active, delist_now = ingest.next_state(
            missing_count or 0, bool(is_active), result
        )
        checked += 1
        if result == "alive":
            session.execute(
                listed.update()
                .where(
                    listed.c.source == "591",
                    listed.c.source_listing_id == house_id,
                )
                .values(
                    missing_count=0,
                    is_active=True,
                    delisted_at=None,
                    last_seen_at=func.now(),
                )
            )
        elif delist_now:
            delisted += 1
            session.execute(
                listed.update()
                .where(
                    listed.c.source == "591",
                    listed.c.source_listing_id == house_id,
                )
                .values(
                    missing_count=missing,
                    is_active=False,
                    delisted_at=func.now(),
                )
            )
        else:
            session.execute(
                listed.update()
                .where(
                    listed.c.source == "591",
                    listed.c.source_listing_id == house_id,
                )
                .values(missing_count=missing)
            )
        if index % 100 == 0:
            session.commit()
            print(f"[verify] 進度 {index}/{len(rows)}，本次下架 {delisted} 筆")
    session.commit()
    print(f"[verify] 確認 {checked} 筆，下架 {delisted} 筆")
    return {"checked": checked, "delisted": delisted}


def _read_scan() -> dict | None:
    if not SCAN_FILE.exists():
        return None
    return json.loads(SCAN_FILE.read_text(encoding="utf-8"))


def _s3():
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint or None,
        aws_access_key_id=settings.s3_access_key_id or None,
        aws_secret_access_key=settings.s3_secret_access_key.get_secret_value()
        or None,
    )


def _download(http: requests.Session, url: str) -> bytes:
    response = ingest.request_html(http, url, timeout=30)
    response.raise_for_status()
    return response.content


def _uploaded_source_ids(s3, bucket: str) -> set[int]:
    """SeaweedFS 上已經有圖片的 591 刊登編號。

    shortcut: 只看 `591/<id>/` 這個前綴存不存在，之前只傳一半的刊登不會補齊；
    要補時刪掉該前綴再跑一次。
    """
    done: set[int] = set()
    for page in s3.get_paginator("list_objects_v2").paginate(
        Bucket=bucket, Prefix="591/", Delimiter="/"
    ):
        for prefix in page.get("CommonPrefixes", []):
            source_id = prefix["Prefix"].split("/")[1]
            if source_id.isdigit():
                done.add(int(source_id))
    return done


def upload_images(
    session: Session,
    http: requests.Session,
    limit: int | None,
    delay: tuple[float, float],
    dry_run: bool,
) -> int:
    listing = tables()["listing"]
    listed = tables()["source_listings"]
    public = (settings.s3_public_url or settings.s3_endpoint).rstrip("/")
    bucket = settings.s3_bucket.strip("/")
    rows = session.execute(
        select(listing.c.id, listing.c.fk_source_listing_id, listing.c.images)
        .join(
            listed,
            (listed.c.source == "591")
            & (listed.c.source_listing_id == listing.c.fk_source_listing_id),
        )
        .where(
            listed.c.is_active.is_(True),
            listing.c.images.is_not(None),
            func.array_length(listing.c.images, 1) > 0,
            listing.c.images[1].not_like(f"{public}%"),
        )
        .order_by(listing.c.id.desc())
    ).all()
    s3 = _s3()
    # 舊資料的 images 還是 591 網址，但圖多半早就上傳過了；用 bucket 內容判斷，避免重抓十幾萬張圖。
    stored = _uploaded_source_ids(s3, bucket)
    rows = [row for row in rows if row[1] not in stored]
    if limit:
        rows = rows[:limit]
    print(f"[images] 待上傳 {len(rows)} 筆刊登（SeaweedFS 已有 {len(stored)} 筆）")
    if dry_run:
        return 0

    done = 0
    for index, (listing_id, source_listing_id, images) in enumerate(rows, start=1):
        if index > 1:
            _sleep(delay)
        uploaded: list[str] = []
        for position, url in enumerate(images, start=1):
            key = f"591/{source_listing_id}/{source_listing_id}_{position:03d}.jpg"
            try:
                body = _download(http, url)
                s3.put_object(
                    Bucket=bucket, Key=key, Body=body, ContentType="image/jpeg"
                )
            except Exception as error:  # 單張失敗就停在這裡，下次執行會重傳整個刊登
                print(f"[images] {source_listing_id} 第 {position} 張失敗：{error}")
                break
            uploaded.append(f"{public}/{bucket}/{key}")
        if not uploaded:
            continue
        session.execute(
            listing.update()
            .where(listing.c.id == listing_id)
            .values(images=uploaded)
        )
        session.commit()
        done += 1
        if index % 50 == 0:
            print(f"[images] 進度 {index}/{len(rows)}")
    print(f"[images] 完成 {done} 筆刊登")
    return done


def _compose(*args: str) -> int:
    """跑腳本自己那份 Nominatim compose；回傳 docker 的 exit code。"""
    if not NOMINATIM_COMPOSE.exists():
        print(f"[nominatim] 找不到 {NOMINATIM_COMPOSE}，不管 docker")
        return 1
    try:
        result = subprocess.run(
            ["docker", "compose", "-f", str(NOMINATIM_COMPOSE), *args],
            capture_output=True,
            text=True,
        )
    except OSError as error:  # 沒裝 docker 或 docker daemon 沒開
        print(f"[nominatim] docker 叫不動：{error}")
        return 1
    if result.returncode != 0:
        print(f"[nominatim] docker compose {' '.join(args)} 失敗：{result.stderr.strip()}")
    return result.returncode


def _wait_nominatim(http: requests.Session) -> bool:
    base = settings.nominatim_url.rstrip("/")
    deadline = time.monotonic() + NOMINATIM_STARTUP_TIMEOUT
    while time.monotonic() < deadline:
        try:
            if http.get(f"{base}/status", timeout=5).status_code == 200:
                return True
        except requests.RequestException:
            pass
        time.sleep(2)
    return False


@contextmanager
def _nominatim_service(http: requests.Session):
    """geocode 用的 Nominatim 只在需要時開著，結束一定關掉（只停不刪）。"""
    if _compose("up", "-d") != 0:
        # 設定壞了（volume 被刪、image 不見、docker 沒開），讓排程直接失敗比默默跳過好。
        raise SystemExit("[geocode] Nominatim 起不來，中止。")
    try:
        if not _wait_nominatim(http):
            print(
                f"[nominatim] {NOMINATIM_STARTUP_TIMEOUT} 秒內沒就緒，"
                "geocode 自己的檢查會跳過這一步"
            )
        yield
    finally:
        _compose("stop")


DISTRICT_ROAD = re.compile(r"^(.+?[區鄉鎮市])(.+?(?:段|路|街|大道))")
CITY_PREFIX = re.compile(r"^(?:台北市|臺北市|新北市)")
# 房東房源沒有 `geocode_source` 欄位，改用 precision 讓地圖知道座標只是推估。
PRECISION_BY_SOURCE = {
    "nominatim": None,
    "nominatim_lane": "lane",
    "nominatim_street": "street",
}


def _address_city(address: str) -> str | None:
    """地址裡的行政區決定縣市；不是雙北（基隆、桃園）就回 None。"""
    return city_of(next((name for name in DISTRICTS if name in address), None))


def address_queries(address: str) -> list[tuple[str, str]]:
    """由精到粗的 Nominatim 查詢；台灣圖資幾乎沒有門牌，所以逐段退到巷弄、路段。"""
    text = address.replace("台", "臺").strip()
    text = re.sub(r"巷{2,}", "巷", re.sub(r"弄{2,}", "弄", text))
    queries = [(text, "nominatim")]

    without_number = re.sub(r"\d+號.*$", "", text)
    without_alley = re.sub(r"\d+弄.*$", "", without_number)
    for query in (without_number, without_alley):
        if query and all(query != existing for existing, _ in queries):
            queries.append((query, "nominatim_lane"))

    city = _address_city(text)
    road = DISTRICT_ROAD.match(CITY_PREFIX.sub("", text))
    if road and city:
        street = f"{city.replace('台', '臺')}{road.group(1)}{road.group(2)}"
        for query in (street, street.replace("館", "舘"), street.replace("舘", "館")):
            if all(query != existing for existing, _ in queries):
                queries.append((query, "nominatim_street"))
    return queries


def _locate(address: str, lookup):
    """依序查詢到第一個在該地址所屬縣市的命中；全落空回 (None, 來源)。"""
    city = _address_city(address)
    if city is None:
        return None, "nominatim"
    names = {city, city.replace("台", "臺")}
    for query, source in address_queries(address):
        hit = lookup(query)
        if (
            hit is not None
            and hit[2] == "matched"
            and hit[0] is not None
            and any(name in (hit[3] or "") for name in names)
        ):
            return hit, source
    return None, "nominatim"


def geocode(
    session: Session,
    http: requests.Session,
    limit: int | None,
    delay: tuple[float, float],
    dry_run: bool,
) -> int:
    base = settings.nominatim_url.rstrip("/")
    listing = tables()["listing"]
    cache = tables()["geocoding_cache"]
    rows = session.execute(
        select(listing.c.id, listing.c.full_address)
        .where(
            listing.c.full_address.is_not(None),
            listing.c.full_address != "",
            listing.c.latitude.is_(None),
        )
        .order_by(listing.c.id.desc())
        .limit(limit or 1_000_000)
    ).all()
    # 房東房源直接寫在 wow.house，沒有 ETL 會幫它補座標，所以一起在這裡定位。
    landlord_rows = session.execute(
        text(
            """
            select id, full_address
            from wow.house
            where source = 'landlord' and is_active
              and latitude is null
              and coalesce(full_address, '') <> ''
            order by id desc
            limit :limit
            """
        ),
        {"limit": limit or 1_000_000},
    ).all()
    jobs = [(row.id, row.full_address, False) for row in rows] + [
        (row.id, row.full_address, True) for row in landlord_rows
    ]
    print(
        f"[geocode] 待定位 {len(rows)} 筆（591）＋ {len(landlord_rows)} 筆（房東）"
    )
    if dry_run:
        return 0

    try:
        http.get(
            f"{base}/search",
            params={"q": "台北市", "format": "json", "limit": 1},
            timeout=8,
        )
    except requests.RequestException:
        print("[geocode] Nominatim 沒有回應，跳過。服務起來後再跑這個步驟即可。")
        return 0

    def lookup(query: str):
        cached = session.execute(
            select(
                cache.c.latitude,
                cache.c.longitude,
                cache.c.status,
                cache.c.matched_address,
            ).where(
                cache.c.provider == "nominatim",
                cache.c.query_address == query,
            )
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
            cache.insert().values(
                provider="nominatim",
                query_address=query,
                latitude=float(first["lat"]) if first else None,
                longitude=float(first["lon"]) if first else None,
                matched_address=first.get("display_name") if first else None,
                status=status,
            )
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

    matched = 0
    for index, (row_id, address, landlord) in enumerate(jobs, start=1):
        if index > 1:
            _sleep(delay)
        try:
            hit, source = _locate(address, lookup)
        except (requests.RequestException, ValueError) as error:
            print(f"[geocode] {row_id} 查詢失敗：{error}")
            continue
        if hit is not None:
            matched += 1
            if landlord:
                session.execute(
                    text(
                        """
                        update wow.house
                        set latitude = :latitude, longitude = :longitude,
                            geocode_precision = :precision
                        where id = :id
                        """
                    ),
                    {
                        "id": row_id,
                        "latitude": hit[0],
                        "longitude": hit[1],
                        "precision": PRECISION_BY_SOURCE.get(source),
                    },
                )
            else:
                session.execute(
                    listing.update()
                    .where(listing.c.id == row_id)
                    .values(
                        latitude=hit[0],
                        longitude=hit[1],
                        geocode_status="matched",
                        geocode_source=source,
                    )
                )
        elif not landlord:
            session.execute(
                listing.update()
                .where(listing.c.id == row_id)
                .values(geocode_status="not_found", geocode_source="nominatim")
            )
        if index % 100 == 0:
            session.commit()
            print(f"[geocode] 進度 {index}/{len(jobs)}")
    session.commit()
    print(f"[geocode] 定位成功 {matched} 筆")
    return matched


def _refresh_places(session: Session) -> None:
    """趁 Nominatim 還開著，把 POI 複製到助手用的 `wow.place`。

    這一步只影響「靠近某地標」的查詢；失敗時保留舊資料，不讓整段同步中斷。
    """
    try:
        from scripts.import_places import refresh

        print(f"[places] 已刷新 {refresh(session)} 筆 POI")
    except Exception as error:  # 匯入失敗不影響 591 同步
        print(f"[places] POI 刷新失敗（不影響同步）：{error}")


def _run_infer() -> None:
    """591 家具推論：`app.image_detections` / `app.listing_inference`，網站卡片與家具篩選用。"""
    path = Path(__file__).with_name("infer.py")
    result = subprocess.run(
        [sys.executable, "-u", str(path), "--all"], check=False
    )
    if result.returncode != 0:
        print(f"[infer] 家具推論未完成（exit {result.returncode}），同步其餘步驟照常")


def _run_photo_classifiers() -> None:
    """推估新房源的裝潢等級與浴室乾濕分離。

    另開程序跑：torch 等相依只在 vlm extra，載入也慢；沒裝套件、沒放分類器
    或推估失敗時只印出原因，不影響同步的其他步驟。
    """
    for name, script in (
        ("renovation", "classify_renovation.py"),
        ("bathroom", "classify_bathroom.py"),
    ):
        path = Path(__file__).with_name(script)
        result = subprocess.run([sys.executable, str(path)], check=False)
        if result.returncode != 0:
            print(f"[{name}] 推估未完成（exit {result.returncode}），同步其餘步驟照常")


def _run_landlord_analysis() -> None:
    """房東照片的裝潢／乾濕分離上傳時會排入分析，失敗或沒跑完的在這裡補。"""
    path = Path(__file__).with_name("analyze_landlord.py")
    result = subprocess.run([sys.executable, str(path)], check=False)
    if result.returncode != 0:
        print(f"[landlord] 補分析未完成（exit {result.returncode}），同步其餘步驟照常")


def _run_bus_stops() -> None:
    """新北市公車站牌（TDX）每 7 天更新；交通距離重算前要先有站點。"""
    path = Path(__file__).with_name("import_bus_stops.py")
    result = subprocess.run([sys.executable, str(path)], check=False)
    if result.returncode != 0:
        print(f"[bus] 站牌匯入未完成（exit {result.returncode}），同步其餘步驟照常")


@contextmanager
def _single_run():
    """同一時間只准一份同步：兩份一起跑會互踩 last_scan.json 和 missing_count。"""
    lock_path = DATA_DIR / "sync_591.lock"
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    handle = open(lock_path, "w")
    try:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        raise SystemExit("[sync] 已經有一份同步在跑，這次跳過。")
    try:
        yield
    finally:
        handle.close()  # 關檔就釋放鎖，檔案留著不影響下一次


def run_command(args: argparse.Namespace) -> None:
    delay = (args.min_delay, args.max_delay)
    kinds = tuple(int(kind) for kind in args.kinds.split(",") if kind.strip())
    http = ingest.create_session()
    meta: dict | None = None
    with SessionLocal() as session:
        if args.command in ("scan", "all"):
            meta = scan(session, http, kinds, delay, args.dry_run, args.limit)
            if (
                args.command == "all"
                and not meta.get("safe")
                and not meta.get("partial")
            ):
                raise SystemExit("掃描不完整，中止後續步驟")
        if args.command in ("import-new", "all"):
            import_new(session, http, args.limit, delay, args.dry_run)
        if args.command in ("verify", "all"):
            verify(session, http, args.limit, delay, args.dry_run, args.force, meta)
        if args.command in ("images", "all"):
            upload_images(session, http, args.limit, delay, args.dry_run)
        if args.command in ("geocode", "all"):
            # Nominatim 自架，不需要 591 那套反爬間隔；每筆都睡 1~2.5 秒會白等好幾小時。
            manager = nullcontext() if args.dry_run else _nominatim_service(http)
            with manager:
                geocode(session, http, args.limit, (0.0, 0.0), args.dry_run)
                if args.command == "all" and not args.dry_run:
                    _refresh_places(session)
        if args.command == "all" and not args.dry_run:
            _run_infer()
            # images 步驟已把新照片傳上 SeaweedFS，推估才抓得到圖。
            _run_photo_classifiers()
            _run_landlord_analysis()
            # 交通距離重算前先補新北公車站牌（7 天內已同步會自動跳過）。
            _run_bus_stops()
            # 只有 all 會重算交通距離；geocode 不需要 numpy。
            from backend.services.transit import refresh_transit

            count = refresh_transit(session)
            print(f"[transit] 已重算 {count} 筆交通距離")


def main() -> None:
    parser = argparse.ArgumentParser(description="591 定期同步")
    parser.add_argument(
        "command",
        choices=["scan", "import-new", "verify", "images", "geocode", "all"],
    )
    parser.add_argument("--limit", type=int, help="每個步驟最多處理幾筆")
    parser.add_argument("--kinds", default="1,2,3,4", help="要掃的房屋類型，逗號分隔")
    parser.add_argument("--min-delay", type=float, default=1.0)
    parser.add_argument("--max-delay", type=float, default=2.5)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--force",
        action="store_true",
        help="忽略掃描不完整或筆數過少的保護，仍執行下架",
    )
    args = parser.parse_args()
    with _single_run():
        run_command(args)


if __name__ == "__main__":
    main()
