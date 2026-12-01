"""偵測（detection）模組的契約層。

此模組刻意不在頂層 import numpy / torch / pillow 等重型相依，
改以 TYPE_CHECKING 守護，因此即使未安裝偵測依賴（``uv sync``
不加 ``--extra detection``），應用程式仍可正常 import 此模組並優雅降級。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:  # pragma: no cover - 僅供型別檢查
    import numpy as np


@dataclass(frozen=True, slots=True)
class Detection:
    """單一偵測框。box 為原圖像素座標的 (x1, y1, x2, y2)。"""

    label: str
    label_en: str
    class_id: int
    confidence: float
    box: tuple[float, float, float, float]


@dataclass(frozen=True, slots=True)
class DetectionResult:
    model_id: str
    image_width: int
    image_height: int
    detections: list[Detection]
    inference_ms: float


class Detector(Protocol):
    """任何偵測框架（ultralytics / ONNX / 雲端 API）都實作此協定。

    換框架時只需新增一個符合此協定的 backend，並在
    ``backend.detection.backends.BACKENDS`` 註冊一行，其餘程式碼不變。
    """

    def predict(self, image: "np.ndarray", conf: float) -> DetectionResult:
        """對單張 BGR ndarray 進行推論。conf 為信心門檻。"""
        ...
