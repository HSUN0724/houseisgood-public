"""批次影像推論：YOLO26m 家具偵測。

用法（在 wow_site/ 下，先 `uv sync --extra detection-yolo`）：
    uv run python scripts/infer.py --limit 20
    uv run python scripts/infer.py
    uv run python scripts/infer.py --all
    uv run python scripts/infer.py --cpu          # 沒有 CUDA 時的唯一選擇，慢 10~20 倍

沒有可用的 CUDA 會直接中止（不默默退回 CPU），除非加 --cpu。

預設範圍：台北市全部整層住家 + 大安/中山/信義三區的套房與雅房。
已完成的刊登會跳過，可中斷後續跑。結果寫入來源 DB 的 app.image_detections /
app.listing_inference，不會產生網站的 wow.house_facility（那條走
scripts/detect_house_images.py）。

圖片用多執行緒下載，YOLO 用 GPU 批次推論。
"""

import argparse
import io
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
from sqlalchemy import and_, delete, exists, or_, select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.config.settings import get_settings
from backend.models.analytics import ListingImageDetection as ImageDetection
from backend.models.analytics import ListingInference
from backend.models.source import Feature, Listing, SourceListing
from backend.persistence.db.session import SessionLocal
from backend.schemas.search import DISTRICTS, FURNITURE, MAX_RENT, MIN_RENT

MODEL_NAME = "yolo26m"
DEFAULT_DISTRICTS = ["大安區", "中山區", "信義區"]

ALIASES = {
    "bathtub": "bathtub",
    "exhaust fan": "exhaust_fan",
    "microwave": "microwave",
    "mirror": "mirror",
    "range hood": "range_hood",
    "sink": "sink",
    "stove": "stove",
    "gas stove": "stove",
    "induction cooker": "stove",
    "toilet": "toilet",
    "wardrobe": "wardrobe",
    "window": "window",
}

settings = get_settings()


def canonical_label(name: str) -> str | None:
    return ALIASES.get(name.strip().lower().replace("_", " ").replace("-", " "))


def fetch_image(client: httpx.Client, url: str) -> "object | None":
    try:
        response = client.get(url, timeout=30)
        response.raise_for_status()
        from PIL import Image

        return Image.open(io.BytesIO(response.content)).convert("RGB")
    except Exception as error:  # noqa: BLE001 - 單張失敗不應中斷批次
        print(f"  圖片失敗 {url}: {error}", file=sys.stderr)
        return None


def select_listings(db, args):
    stmt = (
        select(Listing, Feature)
        .join(
            SourceListing,
            SourceListing.source_listing_id == Listing.fk_source_listing_id,
        )
        .join(Feature, Feature.source_listing_fk == SourceListing.id)
        .where(
            Listing.rent >= MIN_RENT,
            Listing.rent <= MAX_RENT,
            ~exists().where(ListingInference.listing_id == Listing.id),
        )
    )
    if args.kinds:
        stmt = stmt.where(Listing.kind.in_(args.kinds))
    elif not args.all:
        stmt = stmt.where(
            or_(
                Listing.kind == 1,
                and_(
                    Listing.kind.in_([2, 3, 4]),
                    Feature.district.in_(args.districts or DEFAULT_DISTRICTS),
                ),
            )
        )
    if args.districts:
        stmt = stmt.where(Feature.district.in_(args.districts))
    stmt = stmt.order_by(Listing.id)
    if args.limit:
        stmt = stmt.limit(args.limit)
    return db.execute(stmt).all()


def _require_cuda():
    """沒有 GPU 就直接失敗：CPU 跑上萬筆要好幾小時，不值得默默降級。"""
    import torch

    if not torch.cuda.is_available():
        raise SystemExit("[infer] CUDA 不可用（torch.cuda.is_available() = False），中止。")
    try:
        torch.zeros(1, device="cuda")  # 真的配置一次，才抓得到驅動/初始化錯誤
    except Exception as error:  # noqa: BLE001 - 任何初始化錯誤都該中止
        raise SystemExit(f"[infer] CUDA 初始化失敗：{error}") from error
    return "cuda"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--kinds", type=int, nargs="*", default=None)
    parser.add_argument("--districts", nargs="*", default=None, choices=DISTRICTS)
    parser.add_argument("--min-confidence", type=float, default=settings.detection_min_confidence)
    parser.add_argument("--workers", type=int, default=8, help="圖片下載執行緒數")
    parser.add_argument("--batch", type=int, default=8, help="YOLO 批次大小")
    parser.add_argument("--timing", action="store_true", help="印出每筆各階段耗時")
    parser.add_argument("--all", action="store_true", help="忽略預設範圍，跑所有可推薦刊登")
    parser.add_argument(
        "--cpu", action="store_true", help="強制用 CPU（預設沒有 CUDA 就中止）"
    )
    args = parser.parse_args()

    from ultralytics import YOLO

    if args.cpu:
        device = "cpu"
        print("[infer] 警告：使用 CPU，速度會慢 10~20 倍")
    else:
        device = _require_cuda()
    yolo = YOLO(str(settings.detection_model_dir / "yolo26m_best.pt"))
    print(f"YOLO 載入完成（{device}）")

    with (
        httpx.Client(timeout=30, follow_redirects=True) as client,
        SessionLocal() as db,
        ThreadPoolExecutor(max_workers=args.workers) as pool,
    ):
        rows = select_listings(db, args)
        print(f"待處理 {len(rows)} 筆")
        for index, (listing, feature) in enumerate(rows, start=1):
            source_id = listing.fk_source_listing_id
            urls = [
                (settings.s3_public_url or settings.s3_endpoint).rstrip("/")
                + f"/{settings.s3_bucket.strip('/')}/591/{source_id}/{source_id}_{position:03d}.jpg"
                for position in range(1, len(listing.images or []) + 1)
            ]
            if not urls:
                continue

            db.execute(delete(ImageDetection).where(ImageDetection.listing_id == listing.id))

            download_started = time.perf_counter()
            images = list(pool.map(lambda url: fetch_image(client, url), urls))
            valid = [(position, image) for position, image in enumerate(images, 1) if image is not None]
            downloaded = time.perf_counter()

            if not valid:
                # 照片全抓不到（多半是 images 還沒傳上 SeaweedFS）：不能寫
                # ListingInference，否則這筆之後永遠不會被重跑。
                db.rollback()
                print(f"[{index}/{len(rows)}] listing {listing.id} 照片全部下載失敗，本次略過")
                continue

            detected = 0
            results = (
                yolo.predict(
                    [image for _, image in valid],
                    conf=args.min_confidence,
                    verbose=False,
                    batch=args.batch,
                    device=device,
                )
                if valid
                else []
            )
            yolo_done = time.perf_counter()
            for (position, _), result in zip(valid, results):
                best: dict[str, float] = {}
                for cls, score in zip(result.boxes.cls.tolist(), result.boxes.conf.tolist()):
                    label = canonical_label(result.names[int(cls)])
                    if label is None or label not in FURNITURE:
                        continue
                    best[label] = max(best.get(label, 0.0), float(score))
                for label, score in best.items():
                    db.add(
                        ImageDetection(
                            listing_id=listing.id,
                            position=position,
                            label=label,
                            confidence=score,
                        )
                    )
                    detected += 1

            db.add(
                ListingInference(
                    listing_id=listing.id,
                    image_count=len(urls),
                    model=MODEL_NAME,
                )
            )
            db.commit()
            db_done = time.perf_counter()
            failed = len(urls) - len(valid)
            timing = (
                f"｜下載 {downloaded - download_started:.1f}s"
                f" YOLO {yolo_done - downloaded:.1f}s"
                f" DB {db_done - yolo_done:.1f}s"
                if args.timing
                else ""
            )
            print(
                f"[{index}/{len(rows)}] listing {listing.id} "
                f"（{feature.district}，kind {listing.kind}）"
                f"照片 {len(urls)}、偵測 {detected}"
                + (f"、下載失敗 {failed}" if failed else "")
                + timing
            )


if __name__ == "__main__":
    main()
