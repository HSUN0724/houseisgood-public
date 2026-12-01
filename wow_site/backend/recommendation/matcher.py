"""需求比對與文字依據。

純函式：輸入是 `house_feature` 的布林值與刊登文字，輸出是「符合／未符合／
未知」三組需求，以及每個符合項目的依據。不碰資料庫、不碰 ORM，因此測試只要
丟 dict 進來就好。
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from backend.recommendation.requirements import FACILITY_KEYWORDS, REQUIREMENT_FLAGS

# 設備標籤前面的數量（`1陽台`、`2陽台`）在畫面上讀起來很怪，顯示時只留設備名。
_LEADING_DIGITS = re.compile(r"^\d+")


@dataclass(frozen=True, slots=True)
class RequirementMatch:
    """三組需求，順序沿用使用者勾選的順序。"""

    matched: tuple[str, ...] = ()
    unmet: tuple[str, ...] = ()
    unknown: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Evidence:
    """一項需求的文字依據。

    這裡只處理 `house_feature` 的布林需求；照片偵測的篩選走獨立的 `detected`
    條件（見 `backend/recommendation/detections.py`），不混進這組 matched／
    unmet／unknown。把偵測框接進證據列仍是後續工作。
    """

    requirement: str
    text_claim: str


def flags_from(feature: object) -> dict[str, bool | None]:
    """從 `house_feature` 實體取出各需求的布林值。

    缺欄位一律視為 `None`（未知），不會被誤判成「沒有提供」。
    """
    return {
        requirement: getattr(feature, flag, None)
        for requirement, flag in REQUIREMENT_FLAGS.items()
    }


def evaluate(
    flags: dict[str, bool | None], selected: Sequence[str]
) -> RequirementMatch:
    """把布林值分成符合、未符合、未知三組。

    `None` 是「刊登沒有這個資訊」，與 `False`（明確沒有）不同——前者不能拿來
    說使用者不符合需求，篩選時也只能一起排除（見 `landlord_repository`）。
    """
    matched: list[str] = []
    unmet: list[str] = []
    unknown: list[str] = []
    for requirement in selected:
        value = flags.get(requirement)
        if value is None:
            unknown.append(requirement)
        elif value:
            matched.append(requirement)
        else:
            unmet.append(requirement)
    return RequirementMatch(tuple(matched), tuple(unmet), tuple(unknown))


def build_evidence(
    matched: Sequence[str],
    *,
    pet_text: str | None,
    cook_text: str | None,
    facilities: Sequence[str],
) -> list[Evidence]:
    """為已比對符合的需求產生文字依據。

    寵物與開伙來自刊登的專屬欄位（原文就是「可養寵物」「可開伙」），其餘設備
    來自刊登的設備清單；兩者的說法不同，所以文案分開寫。
    """
    return [
        Evidence(requirement=requirement, text_claim=claim)
        for requirement in matched
        if (claim := _claim(requirement, pet_text, cook_text, facilities)) is not None
    ]


def _claim(
    requirement: str,
    pet_text: str | None,
    cook_text: str | None,
    facilities: Sequence[str],
) -> str | None:
    if requirement == "pet_friendly":
        return f"刊登原文：{pet_text}" if pet_text else "刊登標示可養寵物"
    if requirement == "cooking_allowed":
        return f"刊登原文：{cook_text}" if cook_text else "刊登標示可開伙"

    keyword = FACILITY_KEYWORDS.get(requirement)
    if keyword is None:  # pragma: no cover - 需求都在上表有對照
        return None
    for tag in facilities:
        if keyword in tag:
            return f"刊登設備清單：{_LEADING_DIGITS.sub('', tag)}"
    # 布林值為真但清單找不到對應標籤（例如從其他來源補值）時，不要捏造標籤。
    return "刊登標示提供"
