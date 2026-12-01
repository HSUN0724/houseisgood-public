"""偵測標籤映射與聚合的純函式測試（不需資料庫、不需 ultralytics）。"""

import pytest

from backend.detection import catalog
from backend.detection.labels.house_zh import HOUSE_ZH
from backend.detection.mapping import (
    DEFAULT_PROJECT_CONF,
    aggregate_tags,
    default_project_conf,
    distinct_labels,
    facility_tag,
    threshold_for,
)
from backend.detection.registry import DetectionNotAvailable, DetectorRegistry

# 與 `data/models/yolo26m_best.pt` 的 model.names 一致（字母序）。
MODEL_LABELS = [
    "air conditioner",
    "bathtub",
    "bed",
    "chair",
    "exhaust fan",
    "microwave",
    "mirror",
    "range hood",
    "refrigerator",
    "sink",
    "sofa",
    "stove",
    "table",
    "television",
    "toilet",
    "wardrobe",
    "washing machine",
    "window",
]


def test_label_map_covers_every_model_class() -> None:
    assert set(HOUSE_ZH) == set(MODEL_LABELS)
    assert len(HOUSE_ZH) == 18
    assert all(HOUSE_ZH.values())


def test_facility_tag_returns_none_for_unknown_class() -> None:
    assert facility_tag("bed") == "床"
    assert facility_tag("desk") is None


def test_default_threshold_is_uniform() -> None:
    conf = default_project_conf()
    assert DEFAULT_PROJECT_CONF == 0.4
    assert set(conf.values()) == {0.4}
    assert threshold_for("window", None) == 0.4
    assert threshold_for("bed", {}) == DEFAULT_PROJECT_CONF


def test_aggregate_dedupes_by_tag_and_keeps_max_confidence() -> None:
    per_image = [
        [{"label": "bed", "conf": 0.55}, {"label": "window", "conf": 0.30}],
        [{"label": "bed", "conf": 0.91}, {"label": "sofa", "conf": 0.70}],
    ]
    # window 0.30 低於 0.4，不應進 house_facility。
    assert aggregate_tags(per_image) == [("床", 0.91), ("沙發", 0.70)]


def test_aggregate_ignores_unknown_classes() -> None:
    assert aggregate_tags([[{"label": "desk", "conf": 0.99}]]) == []


def test_aggregate_uses_custom_thresholds() -> None:
    per_image = [[{"label": "mirror", "conf": 0.35}]]
    assert aggregate_tags(per_image) == []  # 預設 0.4
    assert aggregate_tags(per_image, {"mirror": 0.3}) == [("鏡子", 0.35)]


def test_aggregate_orders_by_confidence_then_tag() -> None:
    per_image = [
        [
            {"label": "sofa", "conf": 0.8},
            {"label": "bed", "conf": 0.8},
            {"label": "television", "conf": 0.95},
        ]
    ]
    assert [tag for tag, _ in aggregate_tags(per_image)] == ["電視", "床", "沙發"]


def test_distinct_labels_dedupes_and_filters() -> None:
    detections = [
        {"label": "bed", "conf": 0.9},
        {"label": "bed", "conf": 0.5},
        {"label": "desk", "conf": 0.9},
        {"label": "sofa", "conf": 0.4},
    ]
    assert distinct_labels(detections) == ["bed", "sofa"]
    assert distinct_labels(detections, min_conf=0.6) == ["bed"]


def test_catalog_points_at_the_trained_weights() -> None:
    spec = next(s for s in catalog.DEFAULT_CATALOG if s.id == "yolo26m")
    assert spec.weights == "yolo26m_best.pt"
    assert spec.label_map == "house_zh"


def test_registry_accepts_model_id_or_weights_filename(tmp_path) -> None:
    registry = DetectorRegistry(
        model_dir=tmp_path,
        device="cpu",
        max_loaded=1,
        catalog=catalog.DEFAULT_CATALOG,
    )
    assert registry.resolve_spec("yolo26m").id == "yolo26m"
    assert registry.resolve_spec("yolo26m_best.pt").id == "yolo26m"

    with pytest.raises(DetectionNotAvailable):
        registry.resolve_spec("no-such-model.pt")
