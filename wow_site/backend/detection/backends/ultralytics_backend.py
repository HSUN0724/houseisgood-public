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
    "house_zh": "backend.detection.labels.house_zh:HOUSE_ZH",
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

    @property
    def names(self) -> dict[int, str]:
        """模型內建的類別表（class_id -> 英文名），供啟動時驗證 label map。"""
        return {int(k): str(v) for k, v in self._model.names.items()}

    def predict(self, image, conf: float) -> DetectionResult:
        return self.predict_batch([image], conf)[0]

    def predict_batch(
        self, images: list, conf: float, *, imgsz: int | None = None
    ) -> list[DetectionResult]:
        """一次推論多張圖（ultralytics 會自行分批；呼叫端仍須以鎖序列化）。

        `inference_ms` 是整批的平均值：ultralytics 不提供逐張耗時，且批次推論時
        逐張拆分沒有意義。
        """
        kwargs = {"conf": conf, "verbose": False, "device": self._device}
        if imgsz:
            kwargs["imgsz"] = int(imgsz)
        t0 = time.perf_counter()
        results = self._model.predict(source=list(images), **kwargs)
        elapsed_ms = (time.perf_counter() - t0) * 1000
        per_image_ms = elapsed_ms / max(len(results), 1)
        return [self._to_detection_result(r, per_image_ms) for r in results]

    def _to_detection_result(self, r, inference_ms: float) -> DetectionResult:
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
