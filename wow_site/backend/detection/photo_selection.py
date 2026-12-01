"""照片挑選與浴室候選門檻。

房東流程（`landlord_environment_service`）與 591 的裝潢／浴室批次
（`scripts/classify_*`）必須挑到同一批照片、用同一個候選門檻，否則
訓練與推論看到的樣本不一致。因此規則放在 backend，scripts 反過來 import。
"""

from __future__ import annotations

BATHROOM_HINTS = ("toilet", "bathtub")
# 家具偵測分數低於此值時不視為浴室候選，避免整張平面圖被拉進來。
CANDIDATE_CONFIDENCE = 0.35
# 浴室分類器輸出乾濕分離的最低信心。
MIN_BATHROOM_CONFIDENCE = 0.6


def pick_photos(urls: list[tuple[int, str]], count: int) -> list[tuple[int, str]]:
    """平均挑照片：591 前幾張常是外觀或客廳，只取前 N 張會漏掉衛浴與房間。"""
    if len(urls) <= count:
        return urls
    step = len(urls) / count
    return [urls[int(index * step)] for index in range(count)]
