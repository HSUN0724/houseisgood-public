"""評分的契約層。

真正的評分器（統計模型或載入權重的模型）會很重，也可能暫時無法使用，所以這裡
只定義輸入、輸出與介面；要換實作只需改 `backend/deps.py` 注入的東西，呼叫端
不必變動。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

Grade = Literal["poor", "fair", "good", "excellent"]


@dataclass(frozen=True, slots=True)
class ScoringInput:
    """評分器能拿到的資料。

    刻意是一份扁平的快照而不是 ORM 實體：評分器不該有機會回頭查資料庫（那會
    變成每張卡片一次查詢），也讓這個 package 不必認識 `backend.models`。
    """

    house_id: int
    rent: int
    facility_count: int
    description: str


@dataclass(frozen=True, slots=True)
class ScoreResult:
    total_score: int
    grade: Grade


class Scorer(Protocol):
    def score(self, data: ScoringInput) -> ScoreResult | None:
        """回傳 `None` 代表這間房源無法評分，卡片就不顯示分數區塊。"""
        ...


def grade_for(total_score: int) -> Grade:
    if total_score >= 85:
        return "excellent"
    if total_score >= 70:
        return "good"
    if total_score >= 50:
        return "fair"
    return "poor"
