"""搜尋頁推廣輪播的維護流程。

圖片寫進物件儲存（`promo/<uuid>.<ext>`），資料庫只存 key。新增時先寫圖再
commit，commit 失敗就把剛寫的圖刪掉；刪除時反過來，先 commit 再刪圖——圖片
殘留只是浪費空間，資料列指向不存在的圖則會讓前台破圖。

圖片來源有兩種：

* 後台上傳；
* 只填外部網址：抓對方網站的分享圖（`og:image`）存一份到物件儲存，對方之後
  換圖或下架都不影響輪播。抓不到圖就不存圖（`storage_key` 為 NULL），前台
  改顯示文字卡片。
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlsplit
from uuid import uuid4

import structlog

from backend.integrations.link_preview import LinkPreviewError
from backend.models.admin import AdminAuditLog
from backend.models.promo import PromoSlide
from backend.persistence.db.transaction import Transactional
from backend.persistence.db.unit_of_work import UnitOfWork
from backend.persistence.storage.base import ObjectStorage

logger = structlog.get_logger("promo")

# MIME → (Pillow 格式, 副檔名)。
IMAGE_TYPES = {
    "image/jpeg": ("JPEG", "jpg"),
    "image/png": ("PNG", "png"),
    "image/webp": ("WEBP", "webp"),
}
FORMAT_MIME = {fmt: mime for mime, (fmt, _) in IMAGE_TYPES.items()}
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 20_000_000
# 前台輪播最多幾張；太多張使用者也看不完。
MAX_ACTIVE = 10


class PromoError(Exception):
    status_code = 400


class PromoNotFoundError(PromoError):
    status_code = 404


class PromoValidationError(PromoError):
    status_code = 422


@dataclass(frozen=True)
class PromoFields:
    """可編輯的欄位；`None` 代表「不限」或「沒有」。

    `title` 可以是空字串：只填網址時改用對方網站的標題；上傳圖片時就留空，
    前台用網域或「推薦活動」當替代文字。
    """

    title: str
    link_url: str | None
    enabled: bool
    starts_at: datetime | None
    ends_at: datetime | None
    description: str | None = None


def validate_link(link_url: str | None) -> str | None:
    """只接受站內路徑或 http(s) 網址，擋掉 `javascript:` 之類的連結。"""

    if link_url is None:
        return None
    value = link_url.strip()
    if not value:
        return None
    if value.startswith("/") and not value.startswith("//"):
        return value
    if value.startswith(("https://", "http://")) and len(value) > len("https://"):
        return value
    raise PromoValidationError("連結必須是站內路徑（以 / 開頭）或 http(s) 網址")


def is_external(link_url: str | None) -> bool:
    return bool(link_url) and link_url.startswith(("https://", "http://"))


def validate_period(starts_at: datetime | None, ends_at: datetime | None) -> None:
    if starts_at and ends_at and ends_at <= starts_at:
        raise PromoValidationError("結束時間必須晚於開始時間")


def validate_image(data: bytes, content_type: str) -> str:
    """檢查實際圖片內容，不信任副檔名或瀏覽器傳入的 MIME；回傳副檔名。"""

    if content_type not in IMAGE_TYPES:
        raise PromoValidationError("圖片僅支援 JPEG、PNG、WebP")
    if not data or len(data) > MAX_IMAGE_BYTES:
        raise PromoValidationError("圖片不得超過 5 MB")
    from PIL import Image, UnidentifiedImageError

    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.format != IMAGE_TYPES[content_type][0]:
                raise PromoValidationError("圖片格式與檔案類型不符")
            if image.width * image.height > MAX_PIXELS:
                raise PromoValidationError("圖片解析度不得超過 2,000 萬畫素")
            image.verify()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as error:
        raise PromoValidationError("圖片內容損毀或不是有效圖片") from error
    return IMAGE_TYPES[content_type][1]


def normalize_image(data: bytes) -> tuple[bytes, str, str]:
    """把外部抓來的圖整理成可存的格式，回傳（位元組, MIME, 副檔名）。

    外部網站的 MIME 不可信，直接看內容判斷；JPEG／PNG／WebP 原樣保存，其他
    Pillow 讀得懂的格式（GIF、BMP…）取第一格轉成 WebP。
    """

    from PIL import Image, UnidentifiedImageError

    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.width * image.height > MAX_PIXELS:
                raise PromoValidationError("預覽圖解析度太大")
            mime = FORMAT_MIME.get(image.format or "")
            if mime and not getattr(image, "is_animated", False):
                return data, mime, validate_image(data, mime)
            image.seek(0)
            converted = image.convert("RGBA" if "A" in image.getbands() else "RGB")
            buffer = io.BytesIO()
            converted.save(buffer, format="WEBP", quality=85)
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as error:
        raise PromoValidationError("預覽圖不是有效圖片") from error
    output = buffer.getvalue()
    if len(output) > MAX_IMAGE_BYTES:
        raise PromoValidationError("預覽圖太大")
    return output, "image/webp", "webp"


class PromoService:
    def __init__(
        self, promos, audits, uow: UnitOfWork, storage: ObjectStorage, previews
    ) -> None:
        self.promos = promos
        self.audits = audits
        self.uow = uow
        self.storage = storage
        self.previews = previews

    def image_url(self, slide: PromoSlide) -> str | None:
        return self.storage.url(slide.storage_key) if slide.storage_key else None

    def list_active(self, now: datetime | None = None) -> list[PromoSlide]:
        return self.promos.list_active(now or datetime.now(timezone.utc), MAX_ACTIVE)

    def list_all(self) -> list[PromoSlide]:
        return self.promos.list_all()

    def get(self, promo_id: int) -> PromoSlide:
        slide = self.promos.get(promo_id)
        if slide is None:
            raise PromoNotFoundError("找不到這張輪播圖")
        return slide

    def create(
        self,
        fields: PromoFields,
        image: bytes | None,
        content_type: str | None,
        *,
        actor_admin_id: int,
    ) -> PromoSlide:
        """新增一張輪播；`image` 為 None 時改抓 `link_url` 的分享預覽。"""

        link_url = validate_link(fields.link_url)
        validate_period(fields.starts_at, fields.ends_at)
        title = fields.title.strip()
        description = (fields.description or "").strip() or None
        source = "upload"

        if image is not None:
            extension = validate_image(image, content_type or "")
            data, mime = image, content_type or ""
        else:
            if not is_external(link_url):
                raise PromoValidationError(
                    "沒有上傳圖片時，請在「點擊後前往」填外部網址（http／https），系統會抓取它的預覽圖"
                )
            try:
                preview = self.previews.fetch(link_url)
            except LinkPreviewError as error:
                raise PromoValidationError(f"無法讀取這個網址：{error}") from error
            title = title or preview.title or urlsplit(link_url).hostname or link_url
            description = description or preview.description
            data = mime = extension = None
            source = "text"
            if preview.image:
                try:
                    data, mime, extension = normalize_image(preview.image)
                    source = "link_preview"
                except PromoValidationError:
                    logger.info("預覽圖無法使用，改用文字卡片", link_url=link_url)

        key = None
        if data is not None:
            key = f"promo/{uuid4().hex}.{extension}"
            self.storage.put(key, data, mime)
        try:
            return self._insert(
                fields,
                title=title[:100],
                description=description[:200] if description else None,
                link_url=link_url,
                key=key,
                source=source,
                actor_admin_id=actor_admin_id,
            )
        except Exception:
            if key:
                self._discard(key)
            raise

    @Transactional()
    def _insert(
        self,
        fields: PromoFields,
        *,
        title: str,
        description: str | None,
        link_url: str | None,
        key: str | None,
        source: str,
        actor_admin_id: int,
    ) -> PromoSlide:
        slide = PromoSlide(
            title=title,
            description=description,
            link_url=link_url,
            storage_key=key,
            sort_order=self.promos.next_sort_order(),
            enabled=fields.enabled,
            starts_at=fields.starts_at,
            ends_at=fields.ends_at,
        )
        self.promos.add(slide)
        self._audit(
            "admin.promo.create",
            slide,
            actor_admin_id,
            {"title": slide.title, "source": source},
        )
        return slide

    @Transactional()
    def update(
        self,
        promo_id: int,
        changes: dict,
        *,
        actor_admin_id: int,
    ) -> PromoSlide:
        """只改 `changes` 裡有的欄位（PATCH 語意）。"""

        slide = self.get(promo_id)
        if "link_url" in changes:
            changes["link_url"] = validate_link(changes["link_url"])
        if "title" in changes:
            changes["title"] = changes["title"].strip()
        if "description" in changes:
            changes["description"] = (changes["description"] or "").strip() or None
        validate_period(
            changes.get("starts_at", slide.starts_at),
            changes.get("ends_at", slide.ends_at),
        )
        for name, value in changes.items():
            setattr(slide, name, value)
        slide.updated_at = datetime.now(timezone.utc)
        self._audit(
            "admin.promo.update",
            slide,
            actor_admin_id,
            {"title": slide.title, "fields": sorted(changes)},
        )
        return slide

    @Transactional()
    def move(self, promo_id: int, direction: int, *, actor_admin_id: int) -> list[PromoSlide]:
        """和前一張（-1）或後一張（+1）交換順序；已在頭尾時不動。"""

        slides = self.promos.list_all()
        index = next(
            (i for i, slide in enumerate(slides) if slide.promo_id == promo_id), None
        )
        if index is None:
            raise PromoNotFoundError("找不到這張輪播圖")
        other = index + direction
        if 0 <= other < len(slides):
            # 先重新編號，避免舊資料的 sort_order 重複時交換沒有效果。
            for position, slide in enumerate(slides):
                slide.sort_order = position
            slides[index].sort_order, slides[other].sort_order = other, index
            slides[index], slides[other] = slides[other], slides[index]
            self._audit(
                "admin.promo.reorder",
                slides[other],
                actor_admin_id,
                {"title": slides[other].title, "position": other + 1},
            )
        return slides

    def delete(self, promo_id: int, *, actor_admin_id: int) -> None:
        key = self._delete_row(promo_id, actor_admin_id)
        if key:
            self._discard(key)

    @Transactional()
    def _delete_row(self, promo_id: int, actor_admin_id: int) -> str | None:
        slide = self.get(promo_id)
        key = slide.storage_key
        self._audit("admin.promo.delete", slide, actor_admin_id, {"title": slide.title})
        self.promos.delete(slide)
        return key

    def _audit(self, action: str, slide: PromoSlide, actor_admin_id: int, detail: dict) -> None:
        self.audits.add(
            AdminAuditLog(
                admin_id=actor_admin_id,
                action=action,
                target_type="promo_slide",
                target_id=str(slide.promo_id),
                detail=detail,
            )
        )

    def _discard(self, key: str) -> None:
        try:
            self.storage.delete(key)
        except Exception:
            logger.warning("未能刪除推廣圖片", storage_key=key, exc_info=True)
