"""房東照片的驗證、安全審核與物件儲存。

只處理「照片」本身，不碰刊登資料的欄位與交易；刊登流程由
`backend.services.landlord_service` 串接，失敗清理也由呼叫端決定。
"""

from __future__ import annotations

import io
from uuid import uuid4

import structlog

from backend.landlord.errors import LandlordError
from backend.schemas.landlord import (
    IMAGE_TYPES,
    MAX_IMAGE_BYTES,
    MAX_IMAGES,
    MAX_TOTAL_BYTES,
)
from backend.services.landlord_nsfw_service import (
    PhotoRejected,
    SafetyUnavailable,
    review_uploads,
)

logger = structlog.get_logger("landlord.photos")


def validate_image(data: bytes, content_type: str) -> str:
    """檢查實際圖片內容，不信任副檔名或瀏覽器傳入的 MIME。"""
    if content_type not in IMAGE_TYPES or not data or len(data) > MAX_IMAGE_BYTES:
        raise LandlordError("照片僅支援 JPEG、PNG、WebP，每張不得超過 5 MB。")
    from PIL import Image, UnidentifiedImageError

    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.format != IMAGE_TYPES[content_type][0] or image.width * image.height > 20_000_000:
                raise LandlordError("照片格式不符，或解析度超過 2,000 萬畫素。")
            if getattr(image, "is_animated", False):
                raise LandlordError("請使用非動畫的照片。")
            image.verify()
        with Image.open(io.BytesIO(data)) as image:
            image.load()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as error:
        raise LandlordError("照片內容損毀或不是有效圖片。") from error
    return IMAGE_TYPES[content_type][1]


class LandlordPhotoService:
    """上傳照片的三個步驟：驗證內容、安全審核、寫入物件儲存。"""

    def __init__(self, storage) -> None:
        self.storage = storage

    def validate(self, uploads) -> list[str]:
        """檢查張數、總大小與實際內容；回傳每張的副檔名。"""
        if len(uploads) > MAX_IMAGES or sum(len(data) for data, _ in uploads) > MAX_TOTAL_BYTES:
            raise LandlordError(f"最多 {MAX_IMAGES} 張照片，總大小不得超過 30 MB。")
        return [validate_image(data, mime) for data, mime in uploads]

    def review(self, uploads, image_order) -> None:
        """所有新圖先整批審核；用表單順序回報第幾張違規。"""
        if not uploads:
            return
        # 新增、編輯與分批補圖都經過此入口；舊圖與純文字／排序編輯不重審。
        try:
            review_uploads(uploads)
        except PhotoRejected as error:
            position = image_order.index(f"new:{error.index}") + 1
            raise LandlordError(
                f"第 {position} 張照片未通過安全審核，請更換照片。本次照片均未儲存。", 422,
            ) from error
        except SafetyUnavailable as error:
            raise LandlordError("審核服務暫時無法使用，請稍後再試。本次照片均未儲存。", 503) from error

    def store(self, house_id: int, uploads, extensions: list[str], check_request,
              uploaded: list[str]) -> list[dict]:
        """逐張寫入物件儲存，回傳 `storage_key` / `url`。

        `uploaded` 由呼叫端持有；寫入前就登記，失敗時才能清理本次新檔。
        """
        stored = []
        for (data, mime), extension in zip(uploads, extensions):
            check_request()
            key = f"landlord/{house_id}/{uuid4().hex}.{extension}"
            uploaded.append(key)
            stored.append({"storage_key": key, "url": self.storage.url(key)})
            self.storage.put(key, data, mime)
            check_request()
        return stored

    def discard(self, keys) -> None:
        """只清理本次新寫入的檔案；清理失敗不覆蓋原始錯誤。"""
        for key in keys:
            try:
                self.storage.delete(key)
            except Exception:
                logger.warning("房東上傳失敗後，未能清理本次新圖片", exc_info=True)
