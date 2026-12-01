"""把來源 DB 的資料全量同步到本站資料庫（TRUNCATE + COPY，不動 DDL）。

從後台「批次任務」或命令列執行。來源由 `source_env` 指定（通常是 DEV 的完整
鏡像），目標是本機 `.env` 的 `DATABASE_URL`（PROD）。同步範圍是 `SYNC_TABLES`
的 17 張表，載入成功後再增量複製來源 SeaweedFS 的房源圖片：

---
label: 來源資料同步（DEV → PROD）
runner: server
timeout_seconds: 7200
estimated_seconds: 900
default_every_minutes: 1440
danger: true
params:
  - name: source_env
    label: 來源 .env
    type: str
    default: /home/student/.config/wow/source.env
    help: 讀 POSTGRES_IP／PORT／DB／USER／PASSWORD；同步圖片時另讀 S3_ENDPOINT（必要）與 S3_BUCKET。
  - name: target_env
    label: 目標 .env
    type: str
    default: ""
    help: 留空表示 wow_site/.env（本機 PROD）。
  - name: backup
    label: 覆蓋前備份目標
    type: bool
    default: true
    help: 先備份這 17 張表；備份失敗就中止。
  - name: backup_dir
    label: 備份目錄
    type: str
    default: /home/student/backups
    help: 只在 backup 開啟時使用。
  - name: workdir
    label: 暫存目錄
    type: str
    default: ""
    help: 留空表示系統暫存；dump 未壓縮約 200 MB。
  - name: dump_only
    label: 只匯出與驗證
    type: bool
    default: false
    help: 不寫入目標 DB，先確認來源筆數與 dump 完整（也不同步圖片）。
  - name: sync_images
    label: 同步房源圖片
    type: bool
    default: true
    help: 載入後把來源 SeaweedFS 的圖片增量複製到本機；只新增與覆蓋，不刪除。
  - name: image_transfers
    label: 圖片併發數
    type: int
    default: 8
    minimum: 1
    maximum: 32
    help: 同時傳輸的張數；來源在遠端時受上行頻寬限制，調高幫助有限。
  - name: dry_run
    label: 只報告不寫入
    type: bool
    default: false
    help: 完整跑完檢查與比對，但不備份、不 TRUNCATE、不傳圖片。
---

* 來源表：`lateterm`／`rentdezhun`／`app`，結構由 `alembic/baseline` 固定。
* 本機衍生表：`wow.listing_renovation`、`wow.listing_photo_feature`、
  `wow.place`、`wow.nimby`、`wow.district_boundary`。這些是來源端跑完
  `classify_renovation.py`、`classify_bathroom.py`、`import_places.py`、
  `load_nimby.py`、`import_district_boundaries.py` 的結果。**執行前務必確認
  來源已更新**，否則目標的衍生資料會退版。

每次執行都是「TRUNCATE 整表 → COPY 新資料」，不再 DROP/CREATE：

* 索引、grant、統計與查詢計畫都保留。`pg_dump --clean` 會把 `wow.place` 的
  trigram 索引一起刪掉，這是不再使用它的主因。
* 載入後會清 GIN pending list：COPY 會讓 `ix_place_search_text_trgm` 的
  估計成本從 70 暴增到 1500，查詢因此退回 Seq Scan。
* 結構變更不走這支腳本。欄位不一致時 COPY 失敗，整批回滾。
* `TRUNCATE` 會取 `ACCESS EXCLUSIVE` 鎖，整個交易期間目標站無法讀取這些表；
  請在低流量時段執行。

命令列用法：

    # 只匯出、驗證並列出來源筆數，不碰目標 DB
    uv run python -m scripts.sync_source_data --dump-only

    # 匯出並覆蓋目標 DB（預設先備份目標的 17 張表）
    uv run python -m scripts.sync_source_data

    # 來源 .env 不在預設位置時
    uv run python -m scripts.sync_source_data --source-env /path/to/source.env

注意：

- 不動 schema：PostGIS 安裝在 `lateterm`，`DROP SCHEMA` 會連帶移除
  `wow.mrt_station.location` 的型別。
- 不搬會員相關的表（`app.users`、`favorites`、`conversations`、`email_tokens`），
  本站的帳號以 `wow.users` 為準。
- 需要 `pg_dump`、`pg_restore` 與 `psql`（Homebrew libpq 或 Postgres.app 皆可）。
- 圖片同步以「大小」比對（與先前的 rclone 回填一致）：目標缺少或大小不同就複製，
  目標多出來的物件一律不動。來源設定讀 `source.env` 的 `S3_ENDPOINT`／
  `S3_BUCKET`／`S3_ACCESS_KEY_ID`／`S3_SECRET_ACCESS_KEY`，目標讀本機 `.env`
  的同一組變數（`S3_BUCKET` 預設 `rental-images`）。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

import boto3
from botocore import UNSIGNED
from botocore.config import Config as BotoConfig
from botocore.exceptions import BotoCoreError, ClientError

from scripts.batch_params import load_params

PROJECT_ROOT = Path(__file__).resolve().parents[1]

# 要同步的表。順序不影響 pg_dump（它會依外部鍵相依性排序，父表先 COPY）。
#
# `lateterm.alembic_version` 不在清單內：版本表的唯一來源是
# `wow.alembic_version`，舊表已由 `20261105_03` 移除。
SOURCE_TABLES = (
    "lateterm.listing",
    "lateterm.source_listings",
    "lateterm.ml_listing_features",
    "lateterm.mrt_stations",
    "lateterm.geocoding_cache",
    "lateterm.processed_data",
    "rentdezhun.listing_enrichments",
    "app.image_detections",
    "app.listing_transit",
    "app.listing_inference",
    "app.bus_stops",
    "app.image_rooms",
    "wow.listing_renovation",
    "wow.listing_photo_feature",
    "wow.place",
    "wow.nimby",
    "wow.district_boundary",
)
SYNC_TABLES = SOURCE_TABLES

PG_BIN_CANDIDATES = ("/opt/homebrew/opt/libpq/bin", "/Applications/Postgres.app/Contents/Versions/latest/bin")


@dataclass(frozen=True)
class Connection:
    host: str
    port: int
    database: str
    user: str
    password: str = field(repr=False)


def find_binary(name: str) -> str:
    for directory in PG_BIN_CANDIDATES:
        candidate = Path(directory) / name
        if candidate.exists():
            return str(candidate)
    found = shutil.which(name)
    if found:
        return found
    raise SystemExit(f"找不到 {name}，請安裝 libpq 或 Postgres.app")


def read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def target_connection(env: dict[str, str]) -> Connection:
    url = env.get("DATABASE_URL", "")
    if "+psycopg" in url:
        url = url.replace("postgresql+psycopg://", "postgresql://")
    parts = urlsplit(url)
    if not parts.hostname:
        raise SystemExit("本站 .env 缺少可用的 DATABASE_URL")
    return Connection(
        host=parts.hostname,
        port=parts.port or 5432,
        database=parts.path.lstrip("/"),
        user=unquote(parts.username or ""),
        password=unquote(parts.password or ""),
    )


def source_connection(env: dict[str, str]) -> Connection:
    try:
        return Connection(
            host=env["POSTGRES_IP"],
            port=int(env.get("POSTGRES_PORT", "5432")),
            database=env["POSTGRES_DB"],
            user=env["POSTGRES_USER"],
            password=env["POSTGRES_PASSWORD"],
        )
    except KeyError as exc:
        raise SystemExit(f"來源 .env 缺少 {exc.args[0]}") from exc


DEFAULT_BUCKET = "rental-images"

# SeaweedFS 不驗證 region，但 boto3 需要一個值才會簽章。
_S3_REGION = "us-east-1"

_CONTENT_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


@dataclass(frozen=True)
class S3Config:
    endpoint: str
    bucket: str
    access_key: str = field(default="", repr=False)
    secret_key: str = field(default="", repr=False)


def s3_config(env: dict[str, str], *, missing_hint: str) -> S3Config:
    """從 .env 的值組出 S3 連線參數；缺 `S3_ENDPOINT` 就中止。

    SeaweedFS 的 S3 gateway 預設不驗證，所以帳密可以是空的（改用匿名請求），
    與 `backend/persistence/storage/seaweedfs.py` 同一策略。
    """
    endpoint = env.get("S3_ENDPOINT", "").strip().rstrip("/")
    if not endpoint:
        raise SystemExit(f"缺少 S3_ENDPOINT：{missing_hint}")
    return S3Config(
        endpoint=endpoint,
        bucket=env.get("S3_BUCKET", "").strip().strip("/") or DEFAULT_BUCKET,
        access_key=env.get("S3_ACCESS_KEY_ID", "").strip(),
        secret_key=env.get("S3_SECRET_ACCESS_KEY", "").strip(),
    )


def source_s3_config(env: dict[str, str]) -> S3Config:
    return s3_config(
        env,
        missing_hint="請在來源 .env 加上 S3_ENDPOINT（例：http://localhost:8333）",
    )


def target_s3_config(env: dict[str, str]) -> S3Config:
    return s3_config(
        env,
        missing_hint="本機 .env 的 S3_ENDPOINT 是後端設定，不該缺少",
    )


def create_s3_client(config: S3Config) -> Any:
    """建立 boto3 的 S3 client（建立時不連線）。"""
    signature = "s3v4" if config.access_key and config.secret_key else UNSIGNED
    kwargs: dict[str, Any] = {
        "endpoint_url": config.endpoint,
        "region_name": _S3_REGION,
        # SeaweedFS 的 bucket 位於路徑而非子網域；固定 path-style。
        "config": BotoConfig(
            connect_timeout=5.0,
            read_timeout=20.0,
            retries={"max_attempts": 3, "mode": "standard"},
            s3={"addressing_style": "path"},
            signature_version=signature,
        ),
    }
    if signature == "s3v4":
        kwargs["aws_access_key_id"] = config.access_key
        kwargs["aws_secret_access_key"] = config.secret_key
    return boto3.client("s3", **kwargs)


def content_type_for(key: str, reported: str | None) -> str:
    """優先用來源回報的 Content-Type；是通用值時再依副檔名猜。"""
    if reported and reported not in ("application/octet-stream", "binary/octet-stream"):
        return reported
    return _CONTENT_TYPES.get(Path(key).suffix.lower(), "application/octet-stream")


def object_index(client: Any, bucket: str) -> dict[str, int]:
    """列出整個 bucket：`{key: size}`。"""
    index: dict[str, int] = {}
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket):
        for item in page.get("Contents", []):
            index[item["Key"]] = int(item["Size"])
    return index


def pending_objects(source: dict[str, int], target: dict[str, int]) -> list[str]:
    """目標缺少、或大小不同的 key（大小不同視為要覆蓋）。"""
    return sorted(key for key, size in source.items() if target.get(key, -1) != size)


def _copy_object(
    source_client: Any,
    target_client: Any,
    source_bucket: str,
    target_bucket: str,
    key: str,
) -> None:
    response = source_client.get_object(Bucket=source_bucket, Key=key)
    body = response["Body"].read()
    target_client.put_object(
        Bucket=target_bucket,
        Key=key,
        Body=body,
        ContentType=content_type_for(key, response.get("ContentType")),
        # 一併帶上 user metadata（SeaweedFS 會存成 x-amz-meta-*，如 mtime）。
        Metadata=response.get("Metadata") or {},
    )


def copy_objects(
    source_client: Any,
    target_client: Any,
    source_bucket: str,
    target_bucket: str,
    keys: list[str],
    *,
    workers: int,
) -> tuple[int, list[tuple[str, str]]]:
    """逐張複製；回傳（成功張數, [(key, 錯誤訊息)]）。單張失敗不影響其他張。"""
    copied = 0
    failed: list[tuple[str, str]] = []
    total = len(keys)
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = {
            pool.submit(
                _copy_object,
                source_client,
                target_client,
                source_bucket,
                target_bucket,
                key,
            ): key
            for key in keys
        }
        for future in as_completed(futures):
            key = futures[future]
            try:
                future.result()
            except (BotoCoreError, ClientError, OSError) as error:
                failed.append((key, str(error)))
            else:
                copied += 1
            if (copied + len(failed)) % 500 == 0:
                print(f"  進度 {copied + len(failed):,}/{total:,}")
    return copied, failed


def sync_images(
    source: S3Config,
    target: S3Config,
    *,
    workers: int,
    dry_run: bool,
) -> None:
    """增量複製圖片：只新增與覆蓋，不刪除目標任何物件。"""
    print(f"圖片來源 {source.endpoint}/{source.bucket}")
    print(f"圖片目標 {target.endpoint}/{target.bucket}")
    source_client = create_s3_client(source)
    target_client = create_s3_client(target)

    source_index = object_index(source_client, source.bucket)
    target_index = object_index(target_client, target.bucket)
    print(f"  來源 {len(source_index):,} 物件／目標 {len(target_index):,} 物件")

    pending = pending_objects(source_index, target_index)
    size = sum(source_index[key] for key in pending)
    print(f"  待傳 {len(pending):,} 張／{size / 1_048_576:.1f} MiB")
    if not pending:
        print("  圖片已一致，無需傳輸。")
        return
    if dry_run:
        print("  （--dry-run）略過傳輸。")
        return

    copied, failed = copy_objects(
        source_client,
        target_client,
        source.bucket,
        target.bucket,
        pending,
        workers=workers,
    )
    print(f"  已傳 {copied:,} 張，失敗 {len(failed):,} 張")
    for key, message in failed[:20]:
        print(f"    失敗：{key}（{message}）")

    # 重掃目標確認：不只相信 put 的回應。
    verified = object_index(target_client, target.bucket)
    missing = [key for key in pending if verified.get(key, -1) != source_index[key]]
    if missing:
        raise SystemExit(
            f"圖片同步後仍有 {len(missing):,} 張缺失或大小不符，"
            f"請檢查上面的失敗清單（目標目前 {len(verified):,} 物件）"
        )
    print(f"  驗證通過：目標共 {len(verified):,} 物件")


def write_pgpass(directory: Path, name: str, conn: Connection) -> Path:
    path = directory / name
    path.write_text(
        f"{conn.host}:{conn.port}:{conn.database}:{conn.user}:{conn.password}\n",
        encoding="utf-8",
    )
    path.chmod(0o600)
    return path


def run(cmd: list[str], env: dict[str, str]) -> None:
    result = subprocess.run(cmd, env=env)
    if result.returncode != 0:
        raise SystemExit(f"指令失敗（{result.returncode}）：{' '.join(cmd[:3])} …")


def run_capture(cmd: list[str], env: dict[str, str]) -> str:
    result = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit(f"指令失敗（{result.returncode}）：{result.stderr.strip()}")
    return result.stdout


def psql_base(psql: str, conn: Connection) -> list[str]:
    return [
        psql,
        "-h", conn.host,
        "-p", str(conn.port),
        "-U", conn.user,
        "-d", conn.database,
        "-X",
    ]


def missing_tables(psql: str, conn: Connection, env: dict[str, str], tables: tuple[str, ...]) -> list[str]:
    """回傳資料庫中不存在的表（先檢查，避免 TRUNCATE 清掉沒有替代資料的表）。"""
    values = ", ".join(f"('{name}')" for name in tables)
    sql = f"select t from (values {values}) v(t) where to_regclass(t) is null order by 1"
    output = run_capture([*psql_base(psql, conn), "-tA", "-c", sql], env)
    return [line for line in output.splitlines() if line.strip()]


def table_counts(psql: str, conn: Connection, env: dict[str, str], tables: tuple[str, ...]) -> dict[str, int]:
    """一次查詢取回各表筆數；表不存在時直接拋錯（呼叫前應先檢查）。"""
    parts = [f"select '{name}' as t, count(*) as n from {name}" for name in tables]
    output = run_capture(
        [*psql_base(psql, conn), "-tA", "-F", "\t", "-c", " union all ".join(parts)],
        env,
    )
    parsed: dict[str, int] = {}
    for line in output.splitlines():
        name, _, value = line.partition("\t")
        if name:
            parsed[name] = int(value)
    # 依 SYNC_TABLES 的順序回傳，輸出較好對照。
    return {name: parsed[name] for name in tables if name in parsed}


def truncate_statement(tables: tuple[str, ...]) -> str:
    # 不加 CASCADE：目前只有 4 條外部鍵（全部指向 lateterm.source_listings），
    # 且都在清單內。若未來有清單外的表引用這些表，這裡會失敗而不是默默清空。
    return "TRUNCATE TABLE " + ", ".join(tables)


def analyze_statement(tables: tuple[str, ...]) -> str:
    return "ANALYZE " + ", ".join(tables)


def dumped_tables(path: Path) -> set[str]:
    """串流掃出 dump 檔裡的 COPY 目標；空表也會有 COPY 行。"""
    found: set[str] = set()
    inside = False
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if inside:
                # 資料列可能長得像 "COPY …"，只有在 \. 之後才離開這個區塊。
                if line.rstrip("\r\n") == "\\.":
                    inside = False
                continue
            if line.startswith("COPY "):
                # COPY schema.table (col, ...) FROM stdin;
                found.add(line[5:].split(" ", 1)[0])
                inside = True
    return found


def dump_source(pg_dump: str, conn: Connection, env: dict[str, str], tables: tuple[str, ...], path: Path) -> None:
    cmd = [
        pg_dump,
        "-h", conn.host,
        "-p", str(conn.port),
        "-U", conn.user,
        "-d", conn.database,
        # 只取資料：不產生 DROP/CREATE，索引與 grant 留在目標。
        "--data-only",
        "--no-owner",
        "--no-privileges",
        "-f", str(path),
    ]
    for table in tables:
        cmd += ["-t", table]
    run(cmd, env)


def backup_target(
    pg_dump: str,
    pg_restore: str,
    conn: Connection,
    env: dict[str, str],
    directory: Path,
    tables: tuple[str, ...],
) -> Path:
    """備份目標的同步範圍。TRUNCATE 之後才發現來源不對時，只剩這份可以還原。"""
    directory = directory.expanduser().resolve()
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    path = directory / f"wow_presync_{stamp}.dump"
    cmd = [
        pg_dump,
        "-h", conn.host,
        "-p", str(conn.port),
        "-U", conn.user,
        "-d", conn.database,
        "--no-owner",
        "--no-privileges",
        "-Fc",
        "-f", str(path),
    ]
    for table in tables:
        cmd += ["-t", table]
    run(cmd, env)

    listing = run_capture([pg_restore, "--list", str(path)], env)
    entries = [line for line in listing.splitlines() if " TABLE DATA " in line]
    if len(entries) != len(tables):
        raise SystemExit(
            f"備份驗證失敗：預期 {len(tables)} 張表的資料，實際 {len(entries)} 張（{path}）"
        )
    return path


def gin_indexes(psql: str, conn: Connection, env: dict[str, str], tables: tuple[str, ...]) -> list[str]:
    """同步範圍內所有 GIN 索引（目前是 `wow.place` 的 trigram）。"""
    values = ", ".join(f"('{name}')" for name in tables)
    sql = (
        "select idxns.nspname || '.' || idx.relname "
        "from pg_index i "
        "join pg_class idx on idx.oid = i.indexrelid "
        "join pg_am am on am.oid = idx.relam "
        "join pg_class tab on tab.oid = i.indrelid "
        "join pg_namespace tabns on tabns.oid = tab.relnamespace "
        "join pg_namespace idxns on idxns.oid = idx.relnamespace "
        f"join (values {values}) v(name) on v.name = tabns.nspname||'.'||tab.relname "
        "where am.amname = 'gin' order by 1"
    )
    output = run_capture([*psql_base(psql, conn), "-tA", "-c", sql], env)
    return [line for line in output.splitlines() if line.strip()]


def post_script(tables: tuple[str, ...], gin: list[str]) -> str:
    """載入後在同一個交易內執行：重建偵測標籤表、清 GIN，再更新統計。"""
    # COPY 進既有 GIN 索引時會先進 pending list（實測 337 頁），planner 的
    # 索引成本會從 70 暴增到 1500，查詢退回 Seq Scan。載入後立刻清掉。
    lines = [
        # 影像偵測的去重標籤（搜尋查詢用它，見 `20261106_02`）。
        "TRUNCATE wow.listing_detection;",
        "INSERT INTO wow.listing_detection (listing_id, label, confidence) "
        "SELECT listing_id, label, max(confidence) FROM ("
        "SELECT listing_id, label, confidence FROM app.image_detections "
        "UNION ALL SELECT listing_id, label, confidence FROM wow.listing_photo_feature"
        ") AS merged GROUP BY listing_id, label;",
        # 關鍵字 bigram 索引（搜尋用它取代 description 的 ILIKE，見 `20261106_03`）。
        "TRUNCATE wow.listing_bigram;",
        "INSERT INTO wow.listing_bigram (listing_id, bigrams) "
        "SELECT l.id, ("
        "  SELECT array_agg(DISTINCT substr(t, i, 2))"
        "  FROM (VALUES (lower(coalesce(l.title, ''))), (lower(coalesce(l.description, '')))) AS v(t)"
        "  CROSS JOIN LATERAL generate_series(1, greatest(length(t) - 1, 0)) AS i"
        ") FROM lateterm.listing AS l;",
        "SELECT gin_clean_pending_list('wow.ix_listing_bigram_gin');",
    ]
    lines += [f"SELECT gin_clean_pending_list('{name}');" for name in gin]
    lines.append(analyze_statement(tables) + ";")
    lines.append("ANALYZE wow.listing_detection;")
    lines.append("ANALYZE wow.listing_bigram;")
    return "\n".join(lines) + "\n"


def apply_dump(
    psql: str,
    conn: Connection,
    env: dict[str, str],
    workdir: Path,
    dump_path: Path,
    tables: tuple[str, ...],
    gin: list[str],
) -> None:
    pre = workdir / "pre.sql"
    post = workdir / "post.sql"
    pre.write_text(
        "CREATE SCHEMA IF NOT EXISTS app;\n" + truncate_statement(tables) + ";\n",
        encoding="utf-8",
    )
    post.write_text(post_script(tables, gin), encoding="utf-8")
    run(
        [
            *psql_base(psql, conn),
            "-v", "ON_ERROR_STOP=1",
            "--single-transaction",
            "-q",
            "-f", str(pre),
            "-f", str(dump_path),
            "-f", str(post),
        ],
        env,
    )


def print_counts(title: str, counts: dict[str, int]) -> None:
    print(f"{title}（{len(counts)} 張表）")
    width = max((len(name) for name in counts), default=0)
    for name, rows in counts.items():
        print(f"  {name.ljust(width)}  {rows:>10,}")


def main() -> None:
    config = load_params()
    source_env_path = Path(config["source_env"]).expanduser()
    target_env_path = (
        Path(config["target_env"]).expanduser()
        if config.get("target_env")
        else PROJECT_ROOT / ".env"
    )
    backup_dir = Path(config["backup_dir"]).expanduser()
    workdir_option = Path(config["workdir"]).expanduser() if config.get("workdir") else None
    dump_only = bool(config["dump_only"])
    backup = bool(config["backup"])
    sync_images_enabled = bool(config["sync_images"])
    image_transfers = int(config["image_transfers"])
    dry_run = bool(config["dry_run"])

    if not source_env_path.exists():
        raise SystemExit(
            f"找不到來源 .env：{source_env_path}"
            "（請用 --source-env 指向 DEV 的 env）"
        )
    source_values = read_env_file(source_env_path)
    source = source_connection(source_values)

    pg_dump = find_binary("pg_dump")
    psql = find_binary("psql")
    pg_restore = None if dump_only or dry_run or not backup else find_binary("pg_restore")

    with tempfile.TemporaryDirectory(prefix="sync-source-", dir=workdir_option) as raw:
        workdir = Path(raw)
        source_env = os.environ | {"PGPASSFILE": str(write_pgpass(workdir, "source.pgpass", source))}

        print("檢查來源表…")
        missing = missing_tables(psql, source, source_env, SYNC_TABLES)
        if missing:
            raise SystemExit("來源缺少以下表，未動目標：\n  " + "\n  ".join(missing))

        dump_path = workdir / "source.sql"
        print(f"匯出 {len(SYNC_TABLES)} 張表…")
        dump_source(pg_dump, source, source_env, SYNC_TABLES, dump_path)
        print(f"  完成：{dump_path.stat().st_size / 1_048_576:.1f} MB")

        found = dumped_tables(dump_path)
        missing = [name for name in SYNC_TABLES if name not in found]
        if missing:
            raise SystemExit("dump 缺少以下表，未動目標：\n  " + "\n  ".join(missing))

        source_counts = table_counts(psql, source, source_env, SYNC_TABLES)
        print_counts("來源筆數", source_counts)

        if dump_only:
            print(f"（--dump-only）暫存於 {dump_path}")
            return

        target_values = read_env_file(target_env_path)
        target = target_connection(target_values)
        target_env = os.environ | {"PGPASSFILE": str(write_pgpass(workdir, "target.pgpass", target))}

        print("檢查目標表…")
        missing = missing_tables(psql, target, target_env, SYNC_TABLES)
        if missing:
            raise SystemExit("目標缺少以下表，未動目標：\n  " + "\n  ".join(missing))

        print_counts("目標目前筆數（即將被覆蓋）", table_counts(psql, target, target_env, SYNC_TABLES))

        if dry_run:
            print("（--dry-run）略過目標備份與載入。")
        else:
            if pg_restore is not None:
                path = backup_target(pg_dump, pg_restore, target, target_env, backup_dir, SYNC_TABLES)
                print(f"目標備份：{path}（{path.stat().st_size / 1_048_576:.1f} MB）")
            else:
                print("略過目標備份（--no-backup）")

            print("TRUNCATE 並載入（單一交易）…")
            gin = gin_indexes(psql, target, target_env, SYNC_TABLES)
            if gin:
                print("  載入後清理 GIN pending list：" + "、".join(gin))
            apply_dump(psql, target, target_env, workdir, dump_path, SYNC_TABLES, gin)

            target_counts = table_counts(psql, target, target_env, SYNC_TABLES)
            print_counts("載入後目標筆數", target_counts)
            mismatched = {
                name: (source_counts.get(name), target_counts.get(name))
                for name in SYNC_TABLES
                if source_counts.get(name) != target_counts.get(name)
            }
            if mismatched:
                for name, (expected, actual) in mismatched.items():
                    print(f"  筆數不一致：{name} 來源={expected} 目標={actual}", flush=True)
                raise SystemExit("同步完成但筆數不一致，請檢查上面的表。")

        # DB 筆數對了才動圖片：資料庫有圖、檔案卻沒有，站台就是一片 404。
        if sync_images_enabled:
            print("同步房源圖片…")
            sync_images(
                source_s3_config(source_values),
                target_s3_config(target_values),
                workers=image_transfers,
                dry_run=dry_run,
            )
        else:
            print("（--no-sync-images）略過圖片同步。")
        print("完成。")


if __name__ == "__main__":
    main()
