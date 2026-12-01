"""Laya Vision 全圖分類後端：判斷照片「是否包含窗戶」。

Laya Vision 是小型（201M）非生成式的「決策」VLM：單次 forward 回答 typed
questions（``choice`` / ``score`` / ``noul``），回傳校準過的機率，**不做定位**。
因此這裡用 ``noul``（是非題）問「照片是否包含窗戶」，達門檻時回傳一個涵蓋全圖的
``Detection``（box = 整張圖），未達門檻回空清單。

注意：
- 權重授權為 **CC BY-NC-SA 4.0（非商用）**。
- 模型僅支援英文，且一次一張圖、縮成單一 512px tile。
- 機率門檻建議先用自家標註資料 ``agent.calibrate`` 校準再使用。
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

import structlog

from backend.detection.base import Detection, DetectionResult, Detector
from backend.detection.utils import resolve_device

if TYPE_CHECKING:  # pragma: no cover - 僅供型別檢查
    import numpy as np

logger = structlog.get_logger("detection.laya")

# label_en -> (中文標籤, 問句)。noul 回傳 P(true)，即「照片包含窗戶」的機率。
QUESTIONS: dict[str, tuple[str, str]] = {
    "window": ("窗戶", "Does this photo contain a window?"),
}


class LayaVisionDetector:
    def __init__(self, spec, device: str | None = None):
        # 延遲 import：未安裝 laya 時，此建構子不應被呼叫。
        import laya

        self._spec = spec
        self._device = resolve_device(device)
        self._agent = laya.load_vlm(spec.weights, device=self._device)
        self._questions = {
            label_en: {"type": "noul", "instructions": instructions}
            for label_en, (_, instructions) in QUESTIONS.items()
        }

    def predict(self, image: "np.ndarray", conf: float) -> DetectionResult:
        import numpy as np
        from PIL import Image

        t0 = time.perf_counter()

        # backend 收到的是 OpenCV BGR ndarray；PIL / Laya 預期 RGB。
        rgb = np.ascontiguousarray(image[:, :, ::-1])
        pil = Image.fromarray(rgb)
        height, width = int(image.shape[0]), int(image.shape[1])

        result = self._agent.predict({"image": pil}, self._questions)

        detections: list[Detection] = []
        for label_en, (label_zh, _) in QUESTIONS.items():
            prob = float(result["answers"][label_en]["noul"])
            if prob >= conf:
                detections.append(
                    Detection(
                        label=label_zh,
                        label_en=label_en,
                        class_id=0,
                        confidence=prob,
                        box=(0.0, 0.0, float(width), float(height)),
                    )
                )

        inference_ms = (time.perf_counter() - t0) * 1000
        return DetectionResult(
            model_id=self._spec.id,
            image_width=width,
            image_height=height,
            detections=detections,
            inference_ms=round(inference_ms, 2),
        )
