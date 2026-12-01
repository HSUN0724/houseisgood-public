"""SigLIP 2 全圖分類後端：判斷照片「是否包含窗戶」。

與 ``ultralytics_backend`` / ``yoloworld_backend`` 的差異：SigLIP 2 是圖文
對齊編碼器（zero-shot 分類），**不做定位**。因此這裡只對整張圖判斷是否含窗，
達門檻時回傳一個涵蓋全圖的 ``Detection``（box = 整張圖），未達門檻回空清單。
前端因此仍可沿用既有的疊框與跨模型比較，只是框代表「全圖判定」而非位置。
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

import structlog

from backend.detection.base import Detection, DetectionResult, Detector
from backend.detection.utils import resolve_device

if TYPE_CHECKING:  # pragma: no cover - 僅供型別檢查
    import numpy as np

logger = structlog.get_logger("detection.siglip2")

# SigLIP 2 官方 zero-shot 模板。此 checkpoint 載入的是 Gemma tokenizer，
# 不會自動 lowercase，而模型訓練時文字皆為小寫，因此我們自行 .lower()。
PROMPT_TEMPLATE = "This is a photo of {}."
TEXT_MAX_LENGTH = 64

# label_en -> (中文標籤, 正向候選清單, 負向候選清單)。
# 正/負互斥，推論時對兩組的平均 logit 做 softmax，取正向機率。
# 註：SigLIP 的 logit 含一個很負的 logit_bias，單一 prompt 的 sigmoid 恆接近 0，
# 故一律用「正 vs 負」的相對 softmax（HF 的 zero-shot pipeline 在此版本會回 0）。
# prompt 可依實際資料調整；此組在範例照上分離度最佳。
PRESENCE_LABELS: dict[str, tuple[str, list[str], list[str]]] = {
    "window": (
        "窗戶",
        ["a room with windows"],
        ["a room with no windows"],
    ),
}


class Siglip2Classifier:
    def __init__(self, spec, device: str | None = None):
        # 延遲 import：未安裝 transformers 時，此建構子不應被呼叫。
        import torch
        from transformers import AutoModel, AutoProcessor

        self._spec = spec
        self._torch = torch
        self._device = resolve_device(device)

        self._processor = AutoProcessor.from_pretrained(spec.weights)
        try:
            model = AutoModel.from_pretrained(spec.weights, attn_implementation="sdpa")
        except (ValueError, ImportError) as exc:
            # 某些裝置/版本不支援 sdpa，退回預設 eager。
            logger.warning("detection.siglip2.sdpa_fallback", exc_info=True, detail=str(exc))
            model = AutoModel.from_pretrained(spec.weights)
        self._model = model.to(self._device).eval()

        # 先把每個 label 的正/負候選文字展平成一份清單，並記下索引範圍；
        # 這樣每次推論只需一次 forward 同時處理圖片與文字。
        self._texts: list[str] = []
        self._spans: dict[str, tuple[slice, slice]] = {}
        for label_en, (_, positives, negatives) in PRESENCE_LABELS.items():
            pos_start = len(self._texts)
            self._texts.extend(
                PROMPT_TEMPLATE.format(t).lower() for t in positives
            )
            neg_start = len(self._texts)
            self._texts.extend(
                PROMPT_TEMPLATE.format(t).lower() for t in negatives
            )
            self._spans[label_en] = (
                slice(pos_start, neg_start),
                slice(neg_start, len(self._texts)),
            )

    def predict(self, image: "np.ndarray", conf: float) -> DetectionResult:
        import numpy as np
        from PIL import Image

        torch = self._torch
        t0 = time.perf_counter()

        # backend 收到的是 OpenCV BGR ndarray；PIL / SigLIP 預期 RGB。
        rgb = np.ascontiguousarray(image[:, :, ::-1])
        pil = Image.fromarray(rgb)
        height, width = int(image.shape[0]), int(image.shape[1])

        inputs = self._processor(
            images=pil,
            text=self._texts,
            padding="max_length",
            max_length=TEXT_MAX_LENGTH,
            return_tensors="pt",
        ).to(self._device)
        with torch.no_grad():
            logits = self._model(**inputs).logits_per_image.squeeze(0)  # (num_texts,)

        detections: list[Detection] = []
        for label_en, (label_zh, _, _) in PRESENCE_LABELS.items():
            pos_slice, neg_slice = self._spans[label_en]
            pos_logit = logits[pos_slice].mean()
            neg_logit = logits[neg_slice].mean()
            prob = torch.softmax(torch.stack([pos_logit, neg_logit]), dim=0)[0].item()
            if prob >= conf:
                detections.append(
                    Detection(
                        label=label_zh,
                        label_en=label_en,
                        class_id=0,
                        confidence=float(prob),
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
