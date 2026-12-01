"""圖片下載：URL → BGR ndarray。

刻意不把 URL 直接交給 ultralytics（``predict(source=url)`` 會把檔案寫入
工作目錄並快取）；此處改為自行以 httpx 抓取位元組 → PIL 解碼 → numpy
轉成 BGR(OpenCV 慣例) ndarray，全程不落地，避免污染工作目錄。
"""

from __future__ import annotations

import io
from collections import OrderedDict
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover - 僅供型別檢查
    import numpy as np

MAX_CACHE_ENTRIES = 16


class ImageDownloadError(RuntimeError):
    """圖片下載或解碼失敗。"""


class ImageLoader:
    def __init__(self, timeout: float = 20.0, max_cache: int = MAX_CACHE_ENTRIES):
        self._timeout = timeout
        self._max_cache = max_cache
        self._cache: "OrderedDict[str, np.ndarray]" = OrderedDict()

    def load_bgr(self, url: str) -> "np.ndarray":
        """載入圖片並回傳 BGR ndarray。快取於記憶體，有界。

        重型相依（httpx / numpy / pillow）延遲到這裡才 import，讓未安裝
        detection extra 的環境仍可 import 本模組並啟動應用程式。
        """
        import httpx
        import numpy as np
        from PIL import Image

        cached = self._cache.get(url)
        if cached is not None:
            self._cache.move_to_end(url)
            return cached

        try:
            resp = httpx.get(url, timeout=self._timeout, follow_redirects=True)
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            raise ImageDownloadError(f"圖片下載失敗：{exc}") from exc

        try:
            img = Image.open(io.BytesIO(resp.content)).convert("RGB")
        except Exception as exc:  # PIL 對壞檔拋出多種例外
            raise ImageDownloadError(f"圖片解碼失敗：{exc}") from exc

        # RGB(A) -> BGR，符合 ultralytics 對 ndarray 的慣例。
        arr = np.asarray(img)[:, :, ::-1].copy()

        self._cache[url] = arr
        if len(self._cache) > self._max_cache:
            self._cache.popitem(last=False)
        return arr
