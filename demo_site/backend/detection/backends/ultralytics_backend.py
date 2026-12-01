"""ultralytics（YOLO）偵測後端。"""

from __future__ import annotations

import time

from backend.detection.base import Detection, DetectionResult, Detector
from backend.detection.utils import resolve_device

# 向後相容：resolve_device 已抽到 backend.detection.utils，這裡 re-export。
__all__ = ["UltralyticsDetector", "resolve_device"]

# label_map 名稱 -> 英中對照 dict 的延遲載入。
_LABEL_MAPS = {
    "objects365_zh": "backend.detection.labels.objects365_zh:OBJECTS365_ZH",
}


def _load_label_map(name: str) -> dict[str, str]:
    module_path, _, attr = _LABEL_MAPS[name].partition(":")
    mod = __import__(module_path, fromlist=[attr])
    return getattr(mod, attr)


class UltralyticsDetector:
    def __init__(self, spec, device: str | None = None):
        # 延遲 import：未安裝 ultralytics 時，此建構子不應被呼叫。
        from ultralytics import YOLO

        self._spec = spec
        self._zh = _load_label_map(spec.label_map)
        self._device = resolve_device(device)
        self._model = YOLO(spec.weights)

    def predict(self, image, conf: float) -> DetectionResult:
        # 注意：ultralytics 的 predictor 是共用可變狀態，呼叫端（registry）
        # 必須以鎖序列化，不可併發呼叫本方法。
        t0 = time.perf_counter()
        results = self._model.predict(
            source=image, conf=conf, verbose=False, device=self._device
        )
        inference_ms = (time.perf_counter() - t0) * 1000

        r = results[0]
        # orig_shape 為 (height, width)。
        height, width = int(r.orig_shape[0]), int(r.orig_shape[1])

        detections: list[Detection] = []
        for box in r.boxes:
            class_id = int(box.cls)
            label_en = str(r.names[class_id])  # 模型原生英文名，可控的識別 key
            x1, y1, x2, y2 = (float(v) for v in box.xyxy[0].tolist())
            detections.append(
                Detection(
                    label=self._zh.get(label_en, label_en),
                    label_en=label_en,
                    class_id=class_id,
                    confidence=float(box.conf),
                    box=(x1, y1, x2, y2),
                )
            )

        return DetectionResult(
            model_id=self._spec.id,
            image_width=width,
            image_height=height,
            detections=detections,
            inference_ms=round(inference_ms, 2),
        )
