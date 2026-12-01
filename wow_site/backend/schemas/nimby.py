from pydantic import BaseModel

# 與前端 `frontend/lib/nimby.ts` 的 NIMBY_CATEGORIES 一致。
NIMBY_CATEGORY_LABELS = {
    "gas_station": "加油站/加氣站",
    "funeral": "殯葬設施",
    "incinerator": "焚化廠",
    "waste": "廢棄物處理場",
    "fire_station": "消防分隊",
    "religion": "宗教團體",
    "hospital": "醫院",
}
CATEGORY_BY_LABEL = {label: key for key, label in NIMBY_CATEGORY_LABELS.items()}
DEFAULT_NIMBY_RADIUS_M = 1000


class NimbySite(BaseModel):
    """前端嫌惡設施圖層的一筆點位。"""

    id: str
    category: str
    name: str
    subtype: str
    address: str
    lat: float
    lng: float
