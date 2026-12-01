"""偵測模型登錄：延遲載入 + LRU 回收 + 全域推論鎖。

設計重點：

- **全域單一鎖**：ultralytics 的 predictor 是共用可變狀態，MPS 裝置更是
  非執行緒安全（並發推論會觸發 Metal 斷言、直接 abort 行程）。因此載入與
  推論都以同一把鎖序列化；吞吐擴展靠多 worker 程序，而非多執行緒。
- **LRU**：常駐模型數受 ``detection_max_loaded_models`` 限制，避免大型
  模型（yolo26x 約 400MB 執行期）吃光記憶體。
- **優雅降級**：後端相依（ultralytics / transformers）未安裝、或權重不存在時，
  ``available`` 為 False 且 ``models`` 只列出實際可用的項目，應用程式照常運作。
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from importlib.util import find_spec
from pathlib import Path

import structlog

from backend.detection.backends import BACKENDS, BACKEND_REQUIREMENTS
from backend.detection.base import DetectionResult

logger = structlog.get_logger("detection")


class DetectionNotAvailable(RuntimeError):
    """偵測功能不可用（未安裝依賴或模型目錄不存在）。"""


class DetectorRegistry:
    def __init__(
        self,
        model_dir: Path,
        device: str,
        max_loaded: int,
        catalog,
    ):
        self._model_dir = Path(model_dir)
        self._device = device
        self._max_loaded = max_loaded
        self._catalog = list(catalog)

        self._lock = threading.Lock()
        self._cache: OrderedDict[str, object] = OrderedDict()
        self._weights_versions: dict[str, str] = {}
        self._backend_ok: dict[str, bool] = {}

    # -- 查詢 -------------------------------------------------------------

    def availability(self) -> dict:
        """回傳各模型後端相依與權重的可用狀態（不打重型 import 也能用）。"""
        models = []
        missing: set[str] = set()
        for spec in self._catalog:
            backend_ok = self._backend_available(spec.backend)
            if not backend_ok:
                missing.add(BACKEND_REQUIREMENTS.get(spec.backend, spec.backend))
            models.append(
                {
                    "id": spec.id,
                    "label": spec.label,
                    "weights": spec.weights,
                    "available": backend_ok and self._weights_present(spec),
                }
            )

        any_available = any(m["available"] for m in models)
        if any_available:
            reason = None
        elif missing:
            reason = f"未安裝偵測相依：{'、'.join(sorted(missing))}"
        else:
            reason = "找不到可用的模型權重"
        return {"available": any_available, "models": models, "reason": reason}

    def _backend_available(self, backend: str) -> bool:
        """以 find_spec 檢查該後端需要的套件是否安裝（結果快取）。"""
        cached = self._backend_ok.get(backend)
        if cached is not None:
            return cached

        requirement = BACKEND_REQUIREMENTS.get(backend)
        try:
            ok = requirement is None or find_spec(requirement) is not None
        except (ImportError, ModuleNotFoundError, ValueError):
            ok = False
        if not ok:
            logger.warning(
                "detection.backend.unavailable",
                backend=backend,
                requirement=requirement,
            )
        self._backend_ok[backend] = ok
        return ok

    def _weights_present(self, spec) -> bool:
        """權重可為單一檔案（YOLO .pt）或目錄（HF 模型，如 SigLIP 2）。"""
        path = self._model_dir / spec.weights
        return path.is_file() or path.is_dir()

    def resolve_spec(self, model: str):
        """把「模型 ID」或「權重檔名」解析成 catalog 的 `ModelSpec`。

        允許權重檔名是為了讓 `DETECTION_DEFAULT_MODEL` 可以直接寫
        `yolo26m_best.pt`（見 docs/design/detection.md）。
        """
        spec = self._find_spec(model)
        if spec is None:
            known = "、".join(f"{s.id}（{s.weights}）" for s in self._catalog)
            raise DetectionNotAvailable(f"未知模型：{model}；可用：{known}")
        return spec

    def _find_spec(self, model_id: str):
        for spec in self._catalog:
            if spec.id == model_id:
                return spec
        # 別名：權重檔名（例如 .env 直接寫 DETECTION_DEFAULT_MODEL=yolo26m_best.pt）。
        for spec in self._catalog:
            if spec.weights == model_id:
                return spec
        return None

    # -- 推論 -------------------------------------------------------------

    def predict(self, model_id: str, image, conf: float) -> DetectionResult:
        return self.predict_batch(model_id, [image], conf)[0]

    def load(self, model: str):
        """載入（或取出快取）模型，供健檢與類別驗證。"""
        spec = self.resolve_spec(model)
        if not self._weights_present(spec):
            raise DetectionNotAvailable(f"權重不存在：{spec.weights}")
        with self._lock:
            return self._get_or_load(spec)

    def predict_batch(
        self,
        model_id: str,
        images: list,
        conf: float,
        *,
        imgsz: int | None = None,
        weights_sha256: str | None = None,
    ) -> list[DetectionResult]:
        """一次推論多張圖。ultralytics 的 predictor 非執行緒安全，整批共用一把鎖。"""
        spec = self.resolve_spec(model_id)
        if not self._weights_present(spec):
            raise DetectionNotAvailable(f"權重不存在：{spec.weights}")

        with self._lock:
            # 呼叫端提供權重版本時，避免新 run 沿用同 ID 的舊模型快取。
            # 既有未提供版本的 API／批次呼叫維持原行為。
            if weights_sha256 is not None and self._weights_versions.get(spec.id) != weights_sha256:
                self._cache.pop(spec.id, None)
            detector = self._get_or_load(spec)
            if weights_sha256 is not None:
                self._weights_versions[spec.id] = weights_sha256
            t0 = time.perf_counter()
            batch = getattr(detector, "predict_batch", None)
            if batch is not None:
                results = batch(images, conf, imgsz=imgsz)
            else:
                results = [detector.predict(image, conf) for image in images]
            logger.info(
                "detection.inference",
                model_id=spec.id,
                image_count=len(images),
                box_count=sum(len(r.detections) for r in results),
                wall_ms=round((time.perf_counter() - t0) * 1000, 1),
            )
            return results

    def _get_or_load(self, spec):
        cached = self._cache.get(spec.id)
        if cached is not None:
            self._cache.move_to_end(spec.id)
            return cached

        factory = BACKENDS.get(spec.backend)
        if factory is None:
            raise DetectionNotAvailable(f"不支援的後端：{spec.backend}")

        # 權重路徑解析為絕對路徑，供 backend（YOLO）直接載入。
        weights_path = self._model_dir / spec.weights
        spec_with_path = _WithWeightsPath(spec, str(weights_path))
        try:
            detector = factory(spec_with_path, self._device)
        except Exception as exc:
            # 相依缺失（例如未裝系統庫 libGL）等不應讓整個請求 500，
            # 轉為 503 並保留真實原因供排查。
            logger.warning(
                "detection.load.failed",
                exc_info=True,
                model_id=spec.id,
                backend=spec.backend,
            )
            raise DetectionNotAvailable(f"模型載入失敗：{exc}") from exc

        self._weights_versions.pop(spec.id, None)
        self._cache[spec.id] = detector
        self._cache.move_to_end(spec.id)
        while len(self._cache) > self._max_loaded:
            self._cache.popitem(last=False)
        return detector


class _WithWeightsPath:
    """把 catalog 的權重（檔名或目錄名）換成絕對路徑，供 backend 使用（不改動原 tuple）。"""

    def __init__(self, spec, weights_path: str):
        self.id = spec.id
        self.label = spec.label
        self.weights = weights_path
        self.backend = spec.backend
        self.label_map = spec.label_map
        self.default_conf = spec.default_conf
