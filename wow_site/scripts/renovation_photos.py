"""裝潢等級流程共用的照片工具：網址、挑照片、下載縮圖。

挑照片的規則與浴室候選門檻放在 `backend.detection.photo_selection`，
讓房東流程與 591 批次共用同一份；這裡保留舊的匯入路徑給既有 scripts。
"""

import io
import sys

import httpx

from backend.config.settings import get_settings
from backend.detection.photo_selection import (  # noqa: F401（舊匯入路徑）
    BATHROOM_HINTS,
    CANDIDATE_CONFIDENCE,
    MIN_BATHROOM_CONFIDENCE,
    pick_photos,
)
from backend.models.source import Listing

# 這三個名稱由 backend.detection.photo_selection 提供；在此匯入讓既有
# scripts（label/classify_*）不必改 import 路徑。
__all__ = [
    "BATHROOM_HINTS",
    "CANDIDATE_CONFIDENCE",
    "MIN_BATHROOM_CONFIDENCE",
    "fetch_image",
    "photo_urls",
    "pick_photos",
]

settings = get_settings()


def photo_urls(listing: Listing) -> list[tuple[int, str]]:
    # 與 scripts/infer.py 相同的 SeaweedFS 路徑規則。
    source_id = listing.fk_source_listing_id
    base = (settings.s3_public_url or settings.s3_endpoint).rstrip("/")
    bucket = settings.s3_bucket.strip("/")
    return [
        (position, f"{base}/{bucket}/591/{source_id}/{source_id}_{position:03d}.jpg")
        for position in range(1, len(listing.images or []) + 1)
    ]


def fetch_image(client: httpx.Client, url: str, max_side: int) -> "object | None":
    try:
        response = client.get(url, timeout=30)
        response.raise_for_status()
        from PIL import Image

        image = Image.open(io.BytesIO(response.content)).convert("RGB")
        # 先縮圖：向量模型只吃 224～384 像素，原圖只會拖慢下載後的處理。
        image.thumbnail((max_side, max_side))
        return image
    except Exception as error:  # noqa: BLE001 - 單張失敗不應中斷批次
        print(f"  圖片失敗 {url}: {error}", file=sys.stderr)
        return None
