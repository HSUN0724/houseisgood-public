"""偵測後端工廠。

換框架時：新增一個實作 ``Detector`` 的模組，並在此註冊一行，
``catalog.ModelSpec.backend`` 字串即指向這裡的 key。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from backend.detection.base import Detector

if TYPE_CHECKING:  # pragma: no cover
    from backend.detection.catalog import ModelSpec


def build_ultralytics_detector(spec, device: str) -> Detector:
    # 延遲 import，讓未安裝 ultralytics 的情境不觸發 ImportError。
    from backend.detection.backends.ultralytics_backend import UltralyticsDetector

    return UltralyticsDetector(spec, device)


def build_yoloworld_detector(spec, device: str) -> Detector:
    # 延遲 import，讓未安裝 ultralytics 的情境不觸發 ImportError。
    from backend.detection.backends.yoloworld_backend import YOLOWorldDetector

    return YOLOWorldDetector(spec, device)


def build_siglip2_classifier(spec, device: str) -> Detector:
    # 延遲 import，讓未安裝 transformers 的情境不觸發 ImportError。
    from backend.detection.backends.siglip2_backend import Siglip2Classifier

    return Siglip2Classifier(spec, device)


def build_laya_vision_detector(spec, device: str) -> Detector:
    # 延遲 import，讓未安裝 laya 的情境不觸發 ImportError。
    from backend.detection.backends.laya_backend import LayaVisionDetector

    return LayaVisionDetector(spec, device)


# backend name -> factory(spec, device) -> Detector
BACKENDS: dict[str, "callable"] = {
    "ultralytics": build_ultralytics_detector,
    "yoloworld": build_yoloworld_detector,
    "siglip2": build_siglip2_classifier,
    "laya": build_laya_vision_detector,
}

# backend name -> 需要的頂層套件。供 registry 以 find_spec 輕量檢查可用性
# （不觸發重型 import）。
BACKEND_REQUIREMENTS: dict[str, str] = {
    "ultralytics": "ultralytics",
    "yoloworld": "ultralytics",
    "siglip2": "transformers",
    "laya": "laya",
}
