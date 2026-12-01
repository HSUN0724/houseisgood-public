"""批次推估裝潢等級，寫入 `wow.listing_renovation`。

用法（在 wow_site/ 下，先 `uv sync --extra vlm`、`alembic upgrade head`，並把
scripts/train_renovation.py 訓練出的分類器放到 RENOVATION_MODEL_PATH，預設
data/models/renovation-tier.joblib）：
    uv run python scripts/classify_renovation.py --limit 50 --dry-run   # 只印結果，不寫入
    uv run python scripts/classify_renovation.py
    uv run python scripts/classify_renovation.py --refresh              # 全部重算

`scripts/sync_591.py all` 同步完會自動呼叫這支腳本。只有下列房源會重算，
其餘跳過，可中斷後續跑：

* 還沒推估過；
* 分類器換了（`model` 以向量模型 + 檔案雜湊識別，與檔名無關）；
* 送進模型的照片變了（`photos_fingerprint`）。舊資料沒有指紋時只補指紋、不重算。

照片挑法與訓練時相同（pick_photos，每間 6 張），向量算法也相同（每個模型
各自取平均、正規化，再依分類器記錄的順序串接）。缺少 vlm 套件組或分類器
檔案時以非 0 結束，讓同步流程印出原因後繼續。
"""

import argparse
import hashlib
import sys
import time
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import numpy as np
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from renovation_photos import fetch_image, photo_urls, pick_photos

from backend.config.settings import get_settings
from backend.models.renovation import RENOVATION_TIER_VALUES, ListingRenovation
from backend.models.source import Listing, SourceListing
from backend.persistence.db.session import SessionLocal
from backend.schemas.search import MAX_RENT, MIN_RENT


def log(message: str) -> None:
    print(f"[renovation] {message}", flush=True)


def model_tag(path: Path, bundle: dict) -> str:
    digest = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
    return f"{bundle['backbone']}-{bundle['target']}@{digest}"


def photos_fingerprint(listing: Listing, positions: list[int]) -> str:
    # 用 591 原始網址而非 SeaweedFS 網址：後者只依序號命名，換照片時不會變。
    originals = [(listing.images or [])[position - 1] for position in positions]
    return hashlib.sha256("\n".join(originals).encode()).hexdigest()[:16]


def plan(db, tag: str, args) -> tuple[list[tuple[Listing, list, str]], list[tuple[int, str]]]:
    """回傳 (要推估的房源, 只需補指紋的房源)。"""
    stmt = (
        select(Listing)
        .join(
            SourceListing,
            SourceListing.source_listing_id == Listing.fk_source_listing_id,
        )
        .where(
            Listing.rent >= MIN_RENT,
            Listing.rent <= MAX_RENT,
            SourceListing.is_active.is_(True),
        )
        .order_by(Listing.id)
    )
    if args.ids:
        stmt = stmt.where(Listing.id.in_(args.ids))
    existing = {
        row.listing_id: (row.model, row.photos_fingerprint)
        for row in db.execute(
            select(
                ListingRenovation.listing_id,
                ListingRenovation.model,
                ListingRenovation.photos_fingerprint,
            )
        )
    }

    todo, backfill = [], []
    for listing in db.scalars(stmt):
        photos = pick_photos(photo_urls(listing), args.photos)
        if not photos:
            continue
        fingerprint = photos_fingerprint(listing, [position for position, _ in photos])
        model, stored = existing.get(listing.id, (None, None))
        if args.refresh or model != tag or (stored is not None and stored != fingerprint):
            todo.append((listing, photos, fingerprint))
        elif stored is None:
            backfill.append((listing.id, fingerprint))
    if args.limit:
        todo = todo[: args.limit]
    return todo, backfill


def listing_vector(photo_vectors: list[np.ndarray]) -> np.ndarray:
    # 與 train_renovation.embed_listings 相同：平均後再正規化。
    mean = np.mean(photo_vectors, axis=0)
    return mean / np.linalg.norm(mean)


def predict_probabilities(bundle: dict, backbones: list, listings: list[list]) -> np.ndarray:
    """批次與房東共用原本的平均、正規化、串接及等級順序。"""
    pipeline = bundle["pipeline"]
    order = [list(pipeline.classes_).index(tier) for tier in RENOVATION_TIER_VALUES]
    features = []
    for backbone in backbones:
        vectors = backbone.embed([image for images in listings for image in images])
        offset, per_listing = 0, []
        for images in listings:
            per_listing.append(listing_vector(list(vectors[offset:offset + len(images)])))
            offset += len(images)
        features.append(np.stack(per_listing))
    return pipeline.predict_proba(np.concatenate(features, axis=1))[:, order]


def main() -> None:
    settings = get_settings()
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--model", type=Path, default=settings.renovation_model_path,
        help="train_renovation.py 產出的 .joblib（預設 RENOVATION_MODEL_PATH）",
    )
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--ids", type=int, nargs="*", default=None)
    parser.add_argument("--refresh", action="store_true", help="已算過的房源也重算")
    parser.add_argument("--dry-run", action="store_true", help="只印結果，不寫入資料庫")
    parser.add_argument("--photos", type=int, default=6, help="需與訓練時一致")
    parser.add_argument("--batch", type=int, default=16, help="每批處理幾間房源")
    parser.add_argument("--workers", type=int, default=8, help="圖片下載執行緒數")
    args = parser.parse_args()

    try:
        import joblib
        import sklearn  # noqa: F401 - 分類器反序列化需要
        import torch  # noqa: F401
        import transformers  # noqa: F401
    except ImportError as error:
        raise SystemExit(f"[renovation] 跳過：未安裝 vlm 套件組（uv sync --extra vlm）：{error}")
    if not args.model.exists():
        raise SystemExit(f"[renovation] 跳過：找不到分類器 {args.model}")

    from train_renovation import Backbone

    warnings.filterwarnings("ignore", category=FutureWarning, module="sklearn")
    bundle = joblib.load(args.model)
    if bundle["target"] != "tier" or bundle.get("all_photos"):
        raise SystemExit("[renovation] 只支援以 6 張照片訓練的裝潢等級（tier）分類器。")
    tag = model_tag(args.model, bundle)

    with SessionLocal() as db:
        todo, backfill = plan(db, tag, args)
        if backfill and not args.dry_run:
            db.execute(
                update(ListingRenovation),
                [{"listing_id": i, "photos_fingerprint": fp} for i, fp in backfill],
            )
            db.commit()
            log(f"補上照片指紋 {len(backfill)} 間（不重算）")
        log(f"分類器 {tag}｜待推估 {len(todo)} 間")
        if not todo:
            return

        backbones = [Backbone(name) for name in bundle["backbone"].split("+")]
        log(f"向量模型 {', '.join(b.name for b in backbones)}（{backbones[0].device}）")

        interactive = sys.stdout.isatty()
        started = time.perf_counter()
        counts = dict.fromkeys(RENOVATION_TIER_VALUES, 0)
        with (
            httpx.Client(timeout=30, follow_redirects=True) as client,
            ThreadPoolExecutor(max_workers=args.workers) as pool,
        ):
            for batch_index, start in enumerate(range(0, len(todo), args.batch)):
                batch = todo[start : start + args.batch]
                urls = [url for _, photos, _ in batch for _, url in photos]
                images = dict(zip(urls, pool.map(lambda url: fetch_image(client, url, 512), urls)))

                ready = []
                for listing, photos, fingerprint in batch:
                    valid = [images[url] for _, url in photos if images.get(url) is not None]
                    if valid:
                        ready.append((listing, fingerprint, valid))
                if not ready:
                    continue

                proba = predict_probabilities(bundle, backbones, [valid for _, _, valid in ready])

                rows = []
                for (listing, fingerprint, _), probabilities in zip(ready, proba):
                    tier = RENOVATION_TIER_VALUES[int(probabilities.argmax())]
                    counts[tier] += 1
                    rows.append(
                        {
                            "listing_id": listing.id,
                            "tier": tier,
                            "p_basic": float(probabilities[0]),
                            "p_standard": float(probabilities[1]),
                            "p_premium": float(probabilities[2]),
                            "model": tag,
                            "photos_fingerprint": fingerprint,
                        }
                    )

                if args.dry_run:
                    for row in rows:
                        print(
                            f"  listing {row['listing_id']}｜{row['tier']}"
                            f"｜簡易 {row['p_basic']:.3f} 中等 {row['p_standard']:.3f} 高階 {row['p_premium']:.3f}",
                            flush=True,
                        )
                else:
                    statement = insert(ListingRenovation).values(rows)
                    db.execute(
                        statement.on_conflict_do_update(
                            index_elements=[ListingRenovation.listing_id],
                            set_={
                                column: statement.excluded[column]
                                for column in (
                                    "tier", "p_basic", "p_standard", "p_premium",
                                    "model", "photos_fingerprint",
                                )
                            }
                            | {"analyzed_at": func.now()},
                        )
                    )
                    db.commit()

                done = min(start + args.batch, len(todo))
                elapsed = time.perf_counter() - started
                progress = (
                    f"{done}/{len(todo)}｜{counts}"
                    f"｜剩餘約 {elapsed / done * (len(todo) - done) / 60:.0f} 分鐘"
                )
                # 伺服器上寫進記錄檔時逐行印，終端機上則原地更新。
                if interactive:
                    print(f"  {progress}", end="\r", flush=True)
                elif batch_index % 20 == 0 or done == len(todo):
                    log(progress)
        if interactive:
            print()
    log(f"完成：{counts}")


if __name__ == "__main__":
    main()
