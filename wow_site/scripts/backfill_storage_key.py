"""回填 `wow.house_image.storage_key`：接回爬蟲已經上傳到 SeaweedFS 的圖片。

用法（在 `wow_site/` 目錄執行）：

    uv run python scripts/backfill_storage_key.py --dry-run   # 只統計，不寫入
    uv run python scripts/backfill_storage_key.py             # 實際回填

連線資訊來自環境變數或 `.env`（見 `backend/config/settings.py`）：`DATABASE_URL`
與 `S3_ENDPOINT`／`S3_ACCESS_KEY_ID`／`S3_SECRET_ACCESS_KEY`／`S3_BUCKET`；
未設定 `S3_BUCKET` 時為 `rental-images`。

key 規則見 `docs/design/storage.md` §5：

    <source>/<source_listing_id>/<source_listing_id>_<NNN>.jpg

`<NNN>` 是同一房源的圖片序號（3 位零填充、從 001 起），即
`house_image.sort_order + 1`；副檔名固定 `.jpg`——舊爬蟲上傳時已把 591 的衍生圖
統一存成 JPEG，與來源 `url` 的副檔名（有 png／jpeg／gif）無關。

只寫入「bucket 裡確實存在」的 key，因此：

* 可重複執行，第二次之後不會有任何變動（idempotent），新圖上傳後再跑一次即可。
* 爬蟲新抓、但還沒上傳的圖片不會拿到指向不存在物件的 key。
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

# 讓 `backend` 可被 import，不受執行時的工作目錄影響（同 alembic.ini 的
# prepend_sys_path）。
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text
from sqlalchemy.engine import Connection

from backend.config.settings import settings
from backend.persistence.db.session import engine
from backend.persistence.storage.seaweedfs import create_s3_client

# 由 house_image 推算物件 key（bucket 內的物件一律是 .jpg，見模組 docstring）。
_KEY_EXPR = (
    "h.source || '/' || h.source_listing_id || '/' || h.source_listing_id\n"
    "         || '_' || lpad((i.sort_order + 1)::text, 3, '0') || '.jpg'"
)

# 物件 key 的集合（來自 bucket）與每筆圖片推算出的 key。兩者都是 TEMP 表，
# 只在本次交易內可見，交易結束即消失。
_CREATE_TEMP_TABLES = f"""
CREATE TEMP TABLE bucket_keys (key text PRIMARY KEY) ON COMMIT DROP;

CREATE TEMP TABLE image_keys ON COMMIT DROP AS
SELECT i.house_id,
       i.sort_order,
       i.storage_key AS current_key,
       {_KEY_EXPR} AS computed_key
FROM wow.house_image i
JOIN wow.house h ON h.id = i.house_id;
"""

_INSERT_BUCKET_KEY = text("INSERT INTO bucket_keys (key) VALUES (:key)")

_STATS = text(
    """
SELECT count(*)                                          AS total,
       count(*) FILTER (WHERE k.current_key IS NOT NULL) AS filled,
       count(*) FILTER (WHERE k.current_key IS NULL)     AS unfilled,
       count(*) FILTER (WHERE k.current_key IS NULL
                          AND b.key IS NOT NULL)         AS fillable
FROM image_keys k
LEFT JOIN bucket_keys b ON b.key = k.computed_key
"""
)

_ORPHANS = text(
    """
SELECT count(*) AS orphans
FROM bucket_keys b
WHERE NOT EXISTS (SELECT 1 FROM image_keys k WHERE k.computed_key = b.key)
"""
)

_UPDATE = text(
    """
UPDATE wow.house_image i
SET storage_key = k.computed_key
FROM image_keys k
JOIN bucket_keys b ON b.key = k.computed_key
WHERE i.house_id  = k.house_id
  AND i.sort_order = k.sort_order
  AND i.storage_key IS NULL
"""
)


def list_bucket_keys(client: Any, bucket: str, prefix: str) -> Iterator[str]:
    """列出 bucket 內所有物件的 key（分頁）。"""
    paginator = client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            yield obj["Key"]


def backfill(conn: Connection, keys: list[str], *, dry_run: bool) -> dict[str, int]:
    """在同一個交易內比對 bucket 與資料庫，只回填確實存在的物件。"""
    conn.execute(text(_CREATE_TEMP_TABLES))
    conn.execute(_INSERT_BUCKET_KEY, [{"key": key} for key in keys])

    stats = dict(conn.execute(_STATS).one()._mapping)
    stats["orphans"] = conn.execute(_ORPHANS).scalar_one()
    stats["updated"] = 0 if dry_run else conn.execute(_UPDATE).rowcount
    return stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--dry-run", action="store_true", help="只統計，不寫入資料庫")
    parser.add_argument(
        "--prefix",
        default="",
        help="只掃描 bucket 內此 prefix 的物件（預設：全部）",
    )
    args = parser.parse_args(argv)

    bucket = settings.s3_bucket
    print(f"物件儲存：{settings.s3_endpoint}　bucket={bucket}")
    keys = list(list_bucket_keys(create_s3_client(settings), bucket, args.prefix))
    print(f"bucket 物件數：{len(keys):,}")
    if not keys:
        print("⚠ bucket 內沒有任何物件，請確認 S3_ENDPOINT／S3_BUCKET／帳密設定。")

    with engine.connect() as conn:
        trans = conn.begin()
        stats = backfill(conn, keys, dry_run=args.dry_run)
        if args.dry_run:
            trans.rollback()
        else:
            trans.commit()

    missing = stats["unfilled"] - stats["fillable"]
    print(f"house_image 筆數：{stats['total']:,}")
    print(f"  已有 storage_key：{stats['filled']:,}")
    print(f"  尚未回填：{stats['unfilled']:,}")
    print(f"    其中 bucket 有物件、可回填：{stats['fillable']:,}")
    if missing:
        print(f"    其中 bucket 找不到物件：{missing:,}（新抓但尚未上傳，屬預期）")
    if stats["orphans"]:
        print(f"  bucket 有物件但資料庫沒有對應筆數（孤兒）：{stats['orphans']:,}")
    label = "（--dry-run，未寫入）" if args.dry_run else ""
    print(f"本次更新筆數：{stats['updated']:,}{label}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
