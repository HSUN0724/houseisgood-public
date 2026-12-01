"""「需求」的唯一定義處。

API 參數的驗證、repository 的 WHERE 條件、卡片上的比對結果都從這裡取得需求
名稱與對應的 `wow.house_feature` 欄位。只存欄位名稱（字串）而不 import ORM
欄位物件，本模組因此保持純 Python；`tests/test_recommendation.py` 會檢查每個
名稱都存在於 `HouseFeature` 上，避免哪天改名後只剩「篩選有效、卡片卻不顯示」
這種沒有錯誤訊息的落差。
"""

from typing import Literal

RequirementKey = Literal[
    "pet_friendly",
    "cooking_allowed",
    "balcony",
    "elevator",
    "air_conditioning",
    "washing_machine",
    "refrigerator",
    "bed",
    "wardrobe",
    "parking",
]

# 需求 -> `wow.house_feature` 的布林欄位。
#
# 這些欄位在正式資料上 10,439 筆全部有值（見 PR 說明的實測），NULL 只會出現在
# 尚未補齊時；那時的語意是「未知」，不是「沒有提供」，比對與篩選都必須
# 分開處理（見 `matcher.evaluate()`）。
REQUIREMENT_FLAGS: dict[str, str] = {
    "pet_friendly": "pet_allowed",
    "cooking_allowed": "cooking_allowed",
    "balcony": "has_balcony",
    "elevator": "has_elevator",
    "air_conditioning": "has_air_conditioner",
    "washing_machine": "has_washing_machine",
    "refrigerator": "has_refrigerator",
    "bed": "has_bed",
    "wardrobe": "has_wardrobe",
    "parking": "has_parking",
}

REQUIREMENT_KEYS: tuple[str, ...] = tuple(REQUIREMENT_FLAGS)

# 設備類需求的證據來自 `wow.house_facility` 的標籤。標籤有變體（`陽台`、`1陽台`、
# `平面車位`、`機械車位`…），所以用關鍵字比對而不是完全相等。
FACILITY_KEYWORDS: dict[str, str] = {
    "balcony": "陽台",
    "elevator": "電梯",
    "air_conditioning": "冷氣",
    "washing_machine": "洗衣機",
    "refrigerator": "冰箱",
    "bed": "床",
    "wardrobe": "衣櫃",
    "parking": "車位",
}
