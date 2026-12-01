"""YOLO-World 開放詞彙偵測後端（固定類別，直接寫死於此檔）。

與 ``ultralytics_backend`` 的差異：YOLO-World 是開放詞彙模型，載入後需以
``set_classes`` 指定要偵測的文字提示。此處刻意把提示詞寫死（不從 catalog
傳入），因此不需要更動 ``ModelSpec`` / ``Detector`` 契約。
"""

from __future__ import annotations

import time
from pathlib import Path

import structlog

from backend.detection.base import Detection, DetectionResult, Detector

logger = structlog.get_logger("detection.yoloworld")

# 固定提示詞：要調整 YOLO-World 偵測什麼，只改這裡。
FIXED_CLASSES: tuple[str, ...] = ("window", "desk")

# 提示詞 -> 繁體中文；未命中時 fallback 回英文原字串。
FIXED_CLASSES_ZH: dict[str, str] = {
    "window": "窗戶",
    "desk": "桌子",
}


class YOLOWorldDetector:
    def __init__(self, spec, device: str | None = None):
        # 延遲 import：未安裝 ultralytics 時，此建構子不應被呼叫。
        from ultralytics import YOLOWorld

        # ultralytics 把 CLIP 文字編碼器寫死下載到 WEIGHTS_DIR/clip，沒有參數
        # 可傳，因此直接改它模組層級的 WEIGHTS_DIR（text_model 以 from ... import
        # 綁定名稱，改 SETTINGS 無效），讓 CLIP 與 YOLO 權重同放在
        # detection_model_dir 底下（預設 data/models/clip）。
        import ultralytics.nn.text_model as _text_model

        from backend.config.settings import settings
        from backend.detection.utils import resolve_device

        _text_model.WEIGHTS_DIR = Path(settings.detection_model_dir).resolve()

        self._spec = spec
        self._device = resolve_device(device)
        self._model = YOLOWorld(spec.weights)
        self._model.set_classes(list(FIXED_CLASSES))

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
            label_en = str(r.names[class_id])  # set_classes 傳入的提示詞字串
            x1, y1, x2, y2 = (float(v) for v in box.xyxy[0].tolist())
            detections.append(
                Detection(
                    label=FIXED_CLASSES_ZH.get(label_en, label_en),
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
