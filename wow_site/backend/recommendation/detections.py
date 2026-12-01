"""照片偵測類別的篩選定義。

Web 的「照片偵測」勾選條件走的是 `wow.house_facility` 裡 `source = 'vision'`
的列，和 `requirements.py` 的 `house_feature` 布林欄位是不同來源，因此另外
定義一組 key，不混進 `RequirementKey`。

`chair`（椅子）刻意不列入：模型有這個類別，但訓練樣本極少，目前不開放給
使用者篩選。API 的 `Literal` 沒有它，直接傳 `?detected=chair` 會得到 422。
"""

from typing import Literal

from backend.detection.labels.house_zh import HOUSE_ZH

DetectedKey = Literal[
    "air_conditioner",
    "bed",
    "washing_machine",
    "refrigerator",
    "television",
    "sofa",
    "wardrobe",
    "table",
    "window",
    "toilet",
    "sink",
    "mirror",
    "bathtub",
    "stove",
    "range_hood",
    "microwave",
    "exhaust_fan",
]

# key -> 模型原生類別名（`HOUSE_ZH` 的鍵）。順序就是畫面上的順序。
_DETECTION_MODEL_LABELS: dict[DetectedKey, str] = {
    "air_conditioner": "air conditioner",
    "bed": "bed",
    "washing_machine": "washing machine",
    "refrigerator": "refrigerator",
    "television": "television",
    "sofa": "sofa",
    "wardrobe": "wardrobe",
    "table": "table",
    "window": "window",
    "toilet": "toilet",
    "sink": "sink",
    "mirror": "mirror",
    "bathtub": "bathtub",
    "stove": "stove",
    "range_hood": "range hood",
    "microwave": "microwave",
    "exhaust_fan": "exhaust fan",
}

# key -> `wow.house_facility.tag` 的中文標籤。
#
# 中文只存在 `HOUSE_ZH` 一處；這裡只做 key 的對照，避免投影、匯出與篩選三邊
# 各寫一份而慢慢走鐘。
DETECTION_TAGS: dict[DetectedKey, str] = {
    key: HOUSE_ZH[label] for key, label in _DETECTION_MODEL_LABELS.items()
}

DETECTION_KEYS: tuple[DetectedKey, ...] = tuple(DETECTION_TAGS)

__all__ = ["DETECTION_KEYS", "DETECTION_TAGS", "DetectedKey"]
