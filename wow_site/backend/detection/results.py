"""偵測結果的序列化與權重指紋。

`wow.image_detection.detections` 的 JSON 形狀與 run 版本計算都集中在
這裡，批次與房東流程才不會寫出兩種格式。
"""

from __future__ import annotations

import hashlib
from pathlib import Path


def detections_payload(result) -> list[dict]:
    """`DetectionResult` → 寫入 `wow.image_detection.detections` 的 JSON。"""
    return [
        {
            "label": det.label_en,
            "conf": round(float(det.confidence), 4),
            "box": [round(float(v), 1) for v in det.box],
        }
        for det in result.detections
    ]


def weights_sha256(path: Path) -> str:
    """權重檔指紋；用來判斷是否需要新的 run。"""
    digest = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
