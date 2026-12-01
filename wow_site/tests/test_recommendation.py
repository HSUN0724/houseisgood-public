"""需求比對、文字依據與評分的純函式測試（不需資料庫）。"""

from __future__ import annotations

from typing import get_args

from backend.detection.labels.house_zh import HOUSE_ZH
from backend.models.house import HouseFeature
from backend.recommendation.detections import (
    DETECTION_KEYS,
    DETECTION_TAGS,
    DetectedKey,
)
from backend.recommendation.matcher import (
    build_evidence,
    evaluate,
    flags_from,
)
from backend.recommendation.requirements import REQUIREMENT_FLAGS
from backend.recommendation.scoring import DemoScorer, ScoringInput, grade_for


def test_every_requirement_maps_to_a_real_column() -> None:
    """需求對照表若與 `house_feature` 走鐘，篩選與卡片會各說各話且不會報錯。"""
    missing = [flag for flag in REQUIREMENT_FLAGS.values() if not hasattr(HouseFeature, flag)]
    assert missing == []


def test_evaluate_splits_matched_unmet_and_unknown() -> None:
    flags = {"pet_friendly": True, "elevator": False, "parking": None}
    match = evaluate(flags, ["pet_friendly", "elevator", "parking"])

    assert match.matched == ("pet_friendly",)
    assert match.unmet == ("elevator",)
    assert match.unknown == ("parking",)


def test_evaluate_treats_missing_key_as_unknown() -> None:
    """沒被 `flags_from` 填到的需求（例如尚未補的新欄位）不能算成不符合。"""
    match = evaluate({}, ["balcony"])

    assert match.unknown == ("balcony",)
    assert match.unmet == ()


def test_evaluate_keeps_the_selection_order() -> None:
    flags = {"pet_friendly": True, "elevator": True}
    match = evaluate(flags, ["elevator", "pet_friendly"])

    assert match.matched == ("elevator", "pet_friendly")


def test_flags_from_reads_or_defaults_to_unknown() -> None:
    feature = HouseFeature(house_id=1, pet_allowed=True)
    flags = flags_from(feature)

    assert flags["pet_friendly"] is True
    # 沒填的欄位是 None（未知），不是 False。
    assert flags["elevator"] is None


def test_evidence_uses_listing_text_for_pet_and_cooking() -> None:
    evidence = build_evidence(
        ["pet_friendly", "cooking_allowed"],
        pet_text="可養寵物",
        cook_text="可開伙",
        facilities=[],
    )

    assert [(item.requirement, item.text_claim) for item in evidence] == [
        ("pet_friendly", "刊登原文：可養寵物"),
        ("cooking_allowed", "刊登原文：可開伙"),
    ]


def test_evidence_uses_facility_tags_and_strips_counts() -> None:
    evidence = build_evidence(
        ["balcony", "parking"],
        pet_text=None,
        cook_text=None,
        facilities=["冷氣", "2陽台", "平面車位"],
    )

    assert [item.text_claim for item in evidence] == [
        "刊登設備清單：陽台",
        "刊登設備清單：平面車位",
    ]


def test_evidence_falls_back_when_listing_has_no_text() -> None:
    """布林值為真但找不到對應文字時，說明來源，不要捏造標籤。"""
    evidence = build_evidence(
        ["pet_friendly", "parking"], pet_text=None, cook_text=None, facilities=[]
    )

    assert [item.text_claim for item in evidence] == [
        "刊登標示可養寵物",
        "刊登標示提供",
    ]


def test_demo_scorer_is_stable_for_the_same_house() -> None:
    scorer = DemoScorer()
    data = ScoringInput(house_id=5719, rent=20000, facility_count=5, description="")

    assert scorer.score(data) == scorer.score(data)


def test_demo_scorer_spreads_neighbouring_ids() -> None:
    scorer = DemoScorer()
    scores = {
        scorer.score(
            ScoringInput(house_id=house_id, rent=20000, facility_count=5, description="")
        ).total_score
        for house_id in range(1, 6)
    }

    assert len(scores) == 5
    assert all(0 <= score <= 100 for score in scores)


def test_grade_thresholds() -> None:
    assert grade_for(100) == "excellent"
    assert grade_for(85) == "excellent"
    assert grade_for(84) == "good"
    assert grade_for(70) == "good"
    assert grade_for(69) == "fair"
    assert grade_for(50) == "fair"
    assert grade_for(49) == "poor"


def test_detection_options_reuse_house_zh_and_exclude_chair() -> None:
    """篩選的中文標籤必須和投影用的是同一份，否則勾了也對不到。"""

    assert set(DETECTION_KEYS) == set(get_args(DetectedKey))
    assert "chair" not in DETECTION_TAGS
    assert len(set(DETECTION_TAGS.values())) == len(DETECTION_TAGS)
    assert [tag for tag in DETECTION_TAGS.values() if tag not in HOUSE_ZH.values()] == []
