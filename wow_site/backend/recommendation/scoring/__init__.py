"""評分器的對外入口。

呼叫端一律 `from backend.recommendation.scoring import Scorer`，之後把 `demo.py`
換成 package 內的其他模組時，這行不需要改。
"""

from backend.recommendation.scoring.base import (
    Grade,
    ScoreResult,
    Scorer,
    ScoringInput,
    grade_for,
)
from backend.recommendation.scoring.demo import DemoScorer

__all__ = [
    "DemoScorer",
    "Grade",
    "ScoreResult",
    "Scorer",
    "ScoringInput",
    "grade_for",
]
