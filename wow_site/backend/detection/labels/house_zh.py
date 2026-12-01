"""``yolo26m``（objv1，18 類）的英中對照。

這張表刻意與 ``objects365_zh`` 分開：Objects365 的類別名是 ``couch``／``tv``／
``dining table``，而這個模型權重內的類別名是 ``sofa``／``television``／``table``，
直接沿用會有一半對不到而退回英文。

鍵必須與權重裡的 ``model.names`` 完全一致（順序為模型輸出的字母序）。
新增模型時，先以 ``uv run python scripts/detect_house_images.py --show-model``
確認類別名，再在此處補齊。
"""

from __future__ import annotations

# 英文（模型原生類別名）-> 中文（頁面顯示、`wow.house_facility.tag`）。
HOUSE_ZH: dict[str, str] = {
    "air conditioner": "冷氣",
    "bathtub": "浴缸",
    "bed": "床",
    "chair": "椅子",
    "exhaust fan": "排風扇",
    "microwave": "微波爐",
    "mirror": "鏡子",
    "range hood": "抽油煙機",
    "refrigerator": "冰箱",
    "sink": "水槽",
    "sofa": "沙發",
    "stove": "瓦斯爐",
    "table": "桌子",
    "television": "電視",
    "toilet": "馬桶",
    "wardrobe": "衣櫃",
    "washing machine": "洗衣機",
    "window": "窗戶",
}

__all__ = ["HOUSE_ZH"]
