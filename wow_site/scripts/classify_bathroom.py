"""批次推估浴室乾濕分離，寫入 `wow.listing_photo_feature`。

用法（在 wow_site/ 下，先 `uv sync --extra vlm`、`alembic upgrade head`，並把
scripts/train_bathroom.py 訓練出的分類器放到 BATHROOM_MODEL_PATH，預設
data/models/bathroom-dry-wet.joblib）：
    uv run python scripts/classify_bathroom.py --limit 50 --dry-run   # 只印結果，不寫入
    uv run python scripts/classify_bathroom.py
    uv run python scripts/classify_bathroom.py --refresh              # 全部重算

候選照片是 YOLO 家具偵測（`app.image_detections`）偵測到馬桶或浴缸的照片。
每張照片寫一列：

* `dry_wet_separation`：判為硬體隔間且機率 ≥ --min-confidence（預設 0.6，
  交叉驗證精確率約 98%）。網站把它當成家具標籤使用。
* `bathroom_checked`：其餘（沒有隔間、浴簾、不是浴室或沒把握），只代表處理過。

已用同一個分類器處理過的房源會跳過，可中斷後續跑；`scripts/sync_591.py all`
同步完會自動呼叫。缺少 vlm 套件組或分類器時以非 0 結束，讓同步流程繼續。
"""

import argparse
import hashlib
import sys
import time
import warnings
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import numpy as np
from sqlalchemy import delete, distinct, select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from renovation_photos import fetch_image, BATHROOM_HINTS, CANDIDATE_CONFIDENCE, MIN_BATHROOM_CONFIDENCE

from backend.config.settings import get_settings
from backend.models.analytics import ListingImageDetection
from backend.models.photo_feature import ListingPhotoFeature
from backend.models.source import Listing, SourceListing
from backend.persistence.db.session import SessionLocal
from backend.schemas.search import MAX_RENT, MIN_RENT
from backend.services.listing_service import image_url

MIN_CONFIDENCE = MIN_BATHROOM_CONFIDENCE
POSITIVE = "dry_wet_separation"
CHECKED = "bathroom_checked"


def log(message: str) -> None:
    print(f"[bathroom] {message}", flush=True)


def model_tag(path: Path, bundle: dict) -> str:
    digest = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
    return f"bathroom-{bundle['backbone']}@{digest}"


def plan(db, tag: str, args) -> dict[int, list[tuple[int, str]]]:
    """回傳 listing_id → [(照片位置, 網址)]，只含需要推估的房源。"""
    stmt = (
        select(
            distinct(ListingImageDetection.listing_id),
            ListingImageDetection.position,
            Listing.fk_source_listing_id,
        )
        .join(Listing, Listing.id == ListingImageDetection.listing_id)
        .join(
            SourceListing,
            SourceListing.source_listing_id == Listing.fk_source_listing_id,
        )
        .where(
            ListingImageDetection.label.in_(BATHROOM_HINTS),
            ListingImageDetection.confidence >= CANDIDATE_CONFIDENCE,
            SourceListing.is_active.is_(True),
            Listing.rent >= MIN_RENT,
            Listing.rent <= MAX_RENT,
        )
    )
    if args.ids:
        stmt = stmt.where(ListingImageDetection.listing_id.in_(args.ids))
    candidates: dict[int, list[tuple[int, str]]] = defaultdict(list)
    for listing_id, position, source_id in db.execute(stmt):
        candidates[listing_id].append((position, image_url(source_id, position)))

    # dry-run 可在 migration 套用前執行，不碰 listing_photo_feature。
    if not args.refresh and not args.dry_run:
        done = set(
            db.scalars(
                select(distinct(ListingPhotoFeature.listing_id)).where(
                    ListingPhotoFeature.model == tag
                )
            )
        )
        candidates = {key: value for key, value in candidates.items() if key not in done}
    todo = dict(sorted(candidates.items()))
    if args.limit:
        todo = dict(list(todo.items())[: args.limit])
    return todo


def predict_photos(bundle: dict, backbones: list, images: list, min_confidence: float = MIN_CONFIDENCE) -> list[dict]:
    """原有逐張分類規則，供 591 批次與房東共用。"""
    pipeline = bundle["pipeline"]
    hard_index = list(pipeline.classes_).index("hard")
    features = [backbone.embed(images) for backbone in backbones]
    proba = pipeline.predict_proba(np.concatenate(features, axis=1))
    rows = []
    for probabilities in proba:
        p_hard = float(probabilities[hard_index])
        positive = probabilities.argmax() == hard_index and p_hard >= min_confidence
        rows.append({"label": POSITIVE if positive else CHECKED, "confidence": p_hard})
    return rows


def main() -> None:
    settings = get_settings()
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--model", type=Path, default=settings.bathroom_model_path,
        help="train_bathroom.py 產出的 .joblib（預設 BATHROOM_MODEL_PATH）",
    )
    parser.add_argument("--limit", type=int, default=None, help="最多處理幾間房源")
    parser.add_argument("--ids", type=int, nargs="*", default=None)
    parser.add_argument("--refresh", action="store_true", help="已處理過的房源也重算")
    parser.add_argument("--dry-run", action="store_true", help="只印結果，不寫入資料庫")
    parser.add_argument("--min-confidence", type=float, default=MIN_CONFIDENCE, help="判為乾濕分離的機率門檻")
    parser.add_argument("--batch", type=int, default=16, help="每批處理幾間房源")
    parser.add_argument("--workers", type=int, default=8, help="圖片下載執行緒數")
    args = parser.parse_args()

    try:
        import joblib
        import sklearn  # noqa: F401 - 分類器反序列化需要
        import torch  # noqa: F401
        import transformers  # noqa: F401
    except ImportError as error:
        raise SystemExit(f"[bathroom] 跳過：未安裝 vlm 套件組（uv sync --extra vlm）：{error}")
    if not args.model.exists():
        raise SystemExit(f"[bathroom] 跳過：找不到分類器 {args.model}")

    from train_renovation import Backbone

    warnings.filterwarnings("ignore", category=FutureWarning, module="sklearn")
    bundle = joblib.load(args.model)
    tag = model_tag(args.model, bundle)

    with SessionLocal() as db:
        todo = plan(db, tag, args)
        photo_total = sum(len(photos) for photos in todo.values())
        log(f"分類器 {tag}｜待推估 {len(todo)} 間、{photo_total} 張照片")
        if not todo:
            return

        backbones = [Backbone(name) for name in bundle["backbone"].split("+")]
        log(f"向量模型 {', '.join(b.name for b in backbones)}（{backbones[0].device}）")

        interactive = sys.stdout.isatty()
        started = time.perf_counter()
        listings = list(todo.items())
        found = 0
        with (
            httpx.Client(timeout=30, follow_redirects=True) as client,
            ThreadPoolExecutor(max_workers=args.workers) as pool,
        ):
            for batch_index, start in enumerate(range(0, len(listings), args.batch)):
                batch = listings[start : start + args.batch]
                photos = [(listing_id, position, url) for listing_id, items in batch for position, url in items]
                images = list(pool.map(lambda item: fetch_image(client, item[2], 512), photos))
                ready = [(photo, image) for photo, image in zip(photos, images) if image is not None]

                rows = []
                if ready:
                    predictions = predict_photos(bundle, backbones, [image for _, image in ready], args.min_confidence)
                    for ((listing_id, position, _), _), prediction in zip(ready, predictions):
                        rows.append({"listing_id": listing_id, "position": position, **prediction, "model": tag})
                found += len({row["listing_id"] for row in rows if row["label"] == POSITIVE})

                if args.dry_run:
                    for row in rows:
                        print(
                            f"  listing {row['listing_id']} 照片 {row['position']}"
                            f"｜{row['label']}｜乾濕分離機率 {row['confidence']:.2f}",
                            flush=True,
                        )
                else:
                    # 先刪再寫：換分類器或 --refresh 時，舊結果不會殘留。
                    db.execute(
                        delete(ListingPhotoFeature).where(
                            ListingPhotoFeature.listing_id.in_([listing_id for listing_id, _ in batch])
                        )
                    )
                    if rows:
                        db.execute(ListingPhotoFeature.__table__.insert(), rows)
                    db.commit()

                done = min(start + args.batch, len(listings))
                elapsed = time.perf_counter() - started
                progress = (
                    f"{done}/{len(listings)} 間｜有乾濕分離 {found} 間"
                    f"｜剩餘約 {elapsed / done * (len(listings) - done) / 60:.0f} 分鐘"
                )
                if interactive:
                    print(f"  {progress}", end="\r", flush=True)
                elif batch_index % 20 == 0 or done == len(listings):
                    log(progress)
        if interactive:
            print()
    log(f"完成：{len(listings)} 間中有 {found} 間判為乾濕分離")


if __name__ == "__main__":
    main()
