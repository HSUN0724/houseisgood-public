"""偵測服務：組裝 registry 與圖片下載，提供推論給 API 層。"""

from __future__ import annotations

from functools import lru_cache

from backend.config.settings import settings
from backend.detection import catalog
from backend.detection.base import DetectionResult
from backend.detection.image_loader import ImageDownloadError, ImageLoader
from backend.detection.registry import DetectionNotAvailable, DetectorRegistry
from backend.repositories.protocols import DetectionRepositoryProtocol


@lru_cache
def get_registry() -> DetectorRegistry:
    return DetectorRegistry(
        model_dir=settings.detection_model_dir,
        device=settings.detection_device,
        max_loaded=settings.detection_max_loaded_models,
        catalog=catalog.DEFAULT_CATALOG,
    )


class DetectionService:
    """以 house_id + sort_order 反查圖片網址並推論。

    刻意不接受來自使用者的圖片 URL，避免 SSRF。
    """

    def __init__(self, repository: DetectionRepositoryProtocol):
        self._repository = repository
        self._registry = get_registry()
        self._loader = ImageLoader(timeout=settings.detection_http_timeout)

    def models(self) -> dict:
        return self._registry.availability()

    def analyze(
        self, house_id: int, sort_order: int, model_id: str | None, conf: float
    ) -> tuple[str, DetectionResult]:
        model_id = model_id or settings.detection_default_model

        url = self._repository.image_url(house_id, sort_order)
        if url is None:
            raise KeyError("house_or_image")

        if not settings.detection_enabled:
            raise DetectionNotAvailable("偵測功能已停用")

        try:
            image = self._loader.load_bgr(url)
        except ImportError as exc:
            # 未安裝 detection extra（numpy / pillow / httpx）時，不讓請求 500。
            raise DetectionNotAvailable(f"未安裝偵測相依：{exc}") from exc
        return url, self._registry.predict(model_id, image, conf)
