"""示範用的評分器（**不是真的評分**）。

分數由 `house_id` 的穩定雜湊產生，與房源品質完全無關，只為了讓畫面上的評分
區塊有東西可顯示。用雜湊而不是 `random` 是刻意的：同一間房源在翻頁、重新整理
之後必須拿到同一個分數，否則看起來就像壞掉。

真正的評分器接上之後，改掉 `backend/deps.py` 注入的實作即可，這個檔案可以整
個刪除。
"""

from backend.recommendation.scoring.base import ScoreResult, ScoringInput, grade_for

# Knuth 乘法雜湊常數：夠大、與 101 互質，讓相鄰的 house_id 落在不同分數。
_HASH_MULTIPLIER = 2_654_435_761
_SCORE_RANGE = 101


class DemoScorer:
    def score(self, data: ScoringInput) -> ScoreResult:
        total = (data.house_id * _HASH_MULTIPLIER) % _SCORE_RANGE
        return ScoreResult(total_score=total, grade=grade_for(total))
