"""偵測結果 → `wow.house_facility` 標籤的聚合規則。

刻意不碰資料庫：批次推論（`scripts/detect_house_images.py`）、投影
（`backend/services/facility_projection.py`）與人工抽查
（`scripts/detection_review.py`）共用這裡的純函式，測試不必連線。

設計重點是**兩層門檻**：

* 推論時用低門檻（``INFERENCE_CONF``）把框全部留下，之後調整門檻只需重跑投影
  （數秒），不必重跑數小時的推論。
* 投影時用 ``DEFAULT_PROJECT_CONF``（0.4）。這是未經人工抽查的初值；要調高
  特定類別可用 `--project-conf` 或 `detection_run.project_conf` 覆寫，不必改程式。
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from backend.detection.labels.house_zh import HOUSE_ZH

# 推論時保留的低門檻（與 Label Studio 預標註、ultralytics 預設一致）。
INFERENCE_CONF = 0.25

# 投影時的預設門檻。所有類別一律相同；要調高特定類別請用
# `--project-conf`（寫入 `detection_run.project_conf`），不要改這裡的語意。
DEFAULT_PROJECT_CONF = 0.4

__all__ = [
    "DEFAULT_PROJECT_CONF",
    "INFERENCE_CONF",
    "aggregate_tags",
    "default_project_conf",
    "distinct_labels",
    "facility_tag",
    "threshold_for",
]


def default_project_conf() -> dict[str, float]:
    """建立「類別 -> 投影門檻」的預設表（全部 0.4）。"""
    return dict.fromkeys(HOUSE_ZH, DEFAULT_PROJECT_CONF)


def facility_tag(label_en: str) -> str | None:
    """模型類別名 → 中文標籤；未知類別回 ``None``（不進 `house_facility`）。"""
    return HOUSE_ZH.get(label_en)


def threshold_for(label_en: str, thresholds: Mapping[str, float] | None) -> float:
    """取得某類別的門檻；未設定時回 ``DEFAULT_PROJECT_CONF``。"""
    if thresholds is None:
        return DEFAULT_PROJECT_CONF
    return float(thresholds.get(label_en, DEFAULT_PROJECT_CONF))


def distinct_labels(
    detections: Sequence[Mapping[str, Any]],
    *,
    min_conf: float = 0.0,
) -> list[str]:
    """單張圖的英文類別（去重、排序），寫入 ``image_detection.labels``。"""
    labels = {
        str(d.get("label"))
        for d in detections
        if d.get("label") in HOUSE_ZH and float(d.get("conf", 0.0)) >= min_conf
    }
    return sorted(labels)


def aggregate_tags(
    per_image: Iterable[Sequence[Mapping[str, Any]]],
    thresholds: Mapping[str, float] | None = None,
) -> list[tuple[str, float]]:
    """把一棟房所有圖的偵測框聚合成 ``[(中文標籤, 最高信心)]``。

    * 只留 ``label`` 在 :data:`HOUSE_ZH` 內、且信心 >= 該類門檻的框
    * 同一標籤跨多張圖只留一筆，信心取最大值
    * 依信心由高到低、再依標籤排序（前端只顯示前 8 個，讓最可靠的排前面）
    """
    best: dict[str, float] = {}
    for detections in per_image:
        for det in detections:
            label_en = det.get("label")
            if label_en not in HOUSE_ZH:
                continue
            conf = float(det.get("conf", 0.0))
            if conf < threshold_for(str(label_en), thresholds):
                continue
            tag = HOUSE_ZH[str(label_en)]
            if conf > best.get(tag, 0.0):
                best[tag] = conf
    return sorted(best.items(), key=lambda item: (-item[1], item[0]))
