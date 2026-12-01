"""搜尋與排名的請求契約，以及共用的查詢詞彙。

詞彙表（`KIND_LABELS`、`FURNITURE`、`AMENITIES`…）放在這裡，因為驗證器與
前端 `/api/meta` 都直接依賴它們；服務層與 repository 也從此匯入，避免同一份
對照表散落多處。
"""

from __future__ import annotations

import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

KIND_LABELS = {
    1: "整層住家",
    2: "獨立套房",
    3: "分租套房",
    4: "雅房",
}
KIND_BY_LABEL = {label: kind for kind, label in KIND_LABELS.items()}

# 只保留 591 設備欄位沒有的項目；冰箱、洗衣機、電視、冷氣、床、沙發改由 AMENITIES 供應。
FURNITURE = {
    "bathtub": "浴缸",
    "exhaust_fan": "排風扇",
    "microwave": "微波爐",
    "mirror": "鏡子",
    "range_hood": "抽油煙機",
    "sink": "水槽",
    "stove": "爐子",
    "toilet": "馬桶",
    "window": "窗戶",
    # 不是 YOLO 類別：浴室照片的分類器推估（wow.listing_photo_feature，
    # scripts/classify_bathroom.py），與家具共用篩選與證據流程。
    "dry_wet_separation": "乾濕分離",
}
ALL_LABELS = tuple(FURNITURE)

# 591 刊登的結構化設備標籤（文字來源，不是影像推論）；false 代表刊登未標示。
AMENITIES = {
    "has_refrigerator": "冰箱",
    "has_washing_machine": "洗衣機",
    "has_tv": "電視",
    "has_air_conditioner": "冷氣",
    "has_water_heater": "熱水器",
    "has_bed": "床",
    "has_wardrobe": "衣櫃",
    "has_cable": "第四台",
    "has_internet": "網路",
    "has_gas": "天然瓦斯",
    "has_sofa": "沙發",
    "has_table": "桌椅",
    "has_balcony": "陽台",
    "has_elevator": "電梯",
    "has_parking": "車位",
    "cooking_allowed": "可開伙",
    "pet_allowed": "可養寵物",
}


# 照片推估的裝潢等級（`wow.listing_renovation`，scripts/classify_renovation.py）。
RENOVATION_TIERS = {
    "basic": "簡易裝潢",
    "standard": "中等裝潢",
    "premium": "高階裝潢",
}


def amenity_labels(feature, limit: int | None = None) -> list[str]:
    """設備標籤（`AMENITIES` 的順序）；`limit` 有值時湊滿就停。

    地圖標記只要前 4 個，不必為 3,000 個標記算完 17 個欄位。
    """
    labels: list[str] = []
    for column, name in AMENITIES.items():
        if getattr(feature, column):
            labels.append(name)
            if limit is not None and len(labels) >= limit:
                break
    return labels


DISTRICTS_TAIPEI = (
    "大安區",
    "中山區",
    "信義區",
    "士林區",
    "內湖區",
    "松山區",
    "北投區",
    "中正區",
    "萬華區",
    "大同區",
    "南港區",
    "文山區",
)

DISTRICTS_NEW_TAIPEI = (
    "板橋區",
    "三重區",
    "中和區",
    "永和區",
    "新莊區",
    "新店區",
    "樹林區",
    "鶯歌區",
    "三峽區",
    "淡水區",
    "汐止區",
    "瑞芳區",
    "土城區",
    "蘆洲區",
    "五股區",
    "泰山區",
    "林口區",
    "深坑區",
    "石碇區",
    "坪林區",
    "三芝區",
    "石門區",
    "八里區",
    "平溪區",
    "雙溪區",
    "貢寮區",
    "金山區",
    "萬里區",
    "烏來區",
)

DISTRICTS = DISTRICTS_TAIPEI + DISTRICTS_NEW_TAIPEI

DISTRICTS_BY_CITY = {
    "台北市": DISTRICTS_TAIPEI,
    "新北市": DISTRICTS_NEW_TAIPEI,
}

DISTRICT_ALIASES = {
    "南港區園區": "南港區",
    "松山區民族東路山區": "松山區",
}

ADJACENT = {
    "大安區": ["中正區", "信義區", "文山區", "中山區", "松山區"],
    "中山區": ["大同區", "松山區", "中正區", "大安區", "士林區", "三重區"],
    "信義區": ["大安區", "松山區", "南港區", "文山區"],
    "士林區": ["北投區", "大同區", "中山區", "內湖區", "蘆洲區"],
    "內湖區": ["士林區", "松山區", "南港區", "中山區", "汐止區"],
    "松山區": ["中山區", "信義區", "大安區", "內湖區", "南港區"],
    "北投區": ["士林區", "大同區", "淡水區", "三芝區"],
    "中正區": ["大安區", "中山區", "萬華區", "大同區", "文山區", "永和區", "板橋區"],
    "萬華區": ["中正區", "大同區", "板橋區", "中和區"],
    "大同區": ["中山區", "中正區", "萬華區", "士林區", "北投區", "三重區"],
    "南港區": ["信義區", "松山區", "內湖區", "文山區", "汐止區", "深坑區"],
    "文山區": ["大安區", "信義區", "中正區", "南港區", "新店區", "深坑區"],
    "板橋區": ["中和區", "土城區", "樹林區", "新莊區", "三重區", "永和區", "萬華區", "中正區"],
    "三重區": ["新莊區", "蘆洲區", "五股區", "板橋區", "大同區", "中山區"],
    "中和區": ["板橋區", "土城區", "新店區", "永和區", "萬華區"],
    "永和區": ["中和區", "板橋區", "中正區"],
    "新莊區": ["板橋區", "三重區", "樹林區", "泰山區", "五股區"],
    "新店區": ["中和區", "土城區", "三峽區", "烏來區", "石碇區", "深坑區", "文山區"],
    "樹林區": ["板橋區", "新莊區", "土城區", "三峽區", "鶯歌區"],
    "鶯歌區": ["樹林區", "三峽區"],
    "三峽區": ["鶯歌區", "樹林區", "土城區", "新店區", "烏來區"],
    "淡水區": ["三芝區", "八里區", "北投區"],
    "汐止區": ["內湖區", "南港區", "石碇區", "平溪區", "萬里區"],
    "瑞芳區": ["平溪區", "雙溪區", "貢寮區"],
    "土城區": ["板橋區", "中和區", "樹林區", "三峽區", "新店區"],
    "蘆洲區": ["三重區", "五股區", "士林區"],
    "五股區": ["三重區", "新莊區", "泰山區", "蘆洲區", "八里區"],
    "泰山區": ["新莊區", "五股區", "林口區"],
    "林口區": ["泰山區", "八里區"],
    "深坑區": ["新店區", "石碇區", "南港區", "文山區"],
    "石碇區": ["深坑區", "新店區", "汐止區", "平溪區", "坪林區"],
    "坪林區": ["石碇區", "雙溪區", "烏來區", "三峽區"],
    "三芝區": ["淡水區", "石門區", "北投區"],
    "石門區": ["三芝區", "金山區"],
    "八里區": ["淡水區", "五股區", "林口區"],
    "平溪區": ["石碇區", "瑞芳區", "雙溪區"],
    "雙溪區": ["平溪區", "瑞芳區", "貢寮區", "坪林區"],
    "貢寮區": ["瑞芳區", "雙溪區"],
    "金山區": ["石門區", "萬里區"],
    "萬里區": ["金山區", "汐止區", "瑞芳區"],
    "烏來區": ["新店區", "三峽區", "坪林區"],
}


def city_of(district: str | None) -> str | None:
    """行政區 → 縣市；雙北的區名不重複，所以地址不必另外存城市。"""
    name = normalize_district((district or "").strip())
    return next(
        (city for city, districts in DISTRICTS_BY_CITY.items() if name in districts),
        None,
    )

MIN_RENT = 3000
MAX_RENT = 500000
MAX_AREA_PING = 500
MAX_MRT_DISTANCE_M = 5000
MAX_BUS_DISTANCE_M = 5000
RADAR_MIN_COHORT = 30

RADAR_AXES = (
    ("rent", "租金", "lower"),
    ("area", "空間", "higher"),
    ("rent_per_ping", "每坪租金", "lower"),
    ("mrt", "捷運", "lower"),
    ("amenities", "設備", "higher"),
)

PERSONAL_DIMENSIONS = (
    ("traffic", "交通便利"),
    ("equipment", "設備完善"),
    ("space", "居住空間"),
    ("rent_burden", "租金負擔"),
)

BASIC_ITEM_WEIGHTS = {
    "has_tv": 6.0,
    "has_sofa": 6.0,
    "has_gas": 5.0,
    "bathtub": 4.0,
    "dry_wet_separation": 4.0,
    "has_wardrobe": 4.0,
    "range_hood": 3.0,
    "mirror": 2.4,
    "microwave": 2.4,
    "sink": 2.4,
    "exhaust_fan": 2.4,
    "window": 2.4,
}

PRIORITY_LABELS = {
    "elevator": "有電梯",
    "bathrooms": "衛浴較多",
    "parking": "有停車位",
    "living_rooms": "客廳數量",
    "mrt_500": "近捷運",
    "bus_500": "離公車站近",
    "area": "房屋坪數",
    "bedrooms": "房間較多",
    "high_floor": "喜歡高樓層",
    "low_floor": "低樓層",
}

DISTANCE_PRIORITY_DEFAULTS = {
    "mrt_500": 500,
    "bus_500": 300,
}

DISTANCE_PRIORITY_OPTIONS = {
    "mrt_500": (300, 500, 700, 1000),
    "bus_500": (100, 200, 300, 500),
}

# 坪數優先條件用「區間下界」當門檻代碼：0＝10 坪以下、10＝10–20 坪，依此類推。
AREA_PRIORITY_OPTIONS = (0, 10, 20, 30, 40, 50)
AREA_PRIORITY_DEFAULT = 20
AREA_PRIORITY_LABELS = {
    0: "10 坪以下",
    10: "10–20 坪",
    20: "20–30 坪",
    30: "30–40 坪",
    40: "40–50 坪",
    50: "50 坪以上",
}

PRIORITY_WEIGHTS = {
    0: (),
    1: (1.0,),
    2: (0.60, 0.40),
    3: (0.50, 0.33, 0.17),
    4: (0.40, 0.30, 0.20, 0.10),
    5: (0.33, 0.27, 0.20, 0.13, 0.07),
    6: (0.30, 0.24, 0.18, 0.13, 0.09, 0.06),
    7: (0.27, 0.22, 0.17, 0.13, 0.09, 0.07, 0.05),
    8: (0.25, 0.20, 0.16, 0.13, 0.10, 0.07, 0.05, 0.04),
}

QUANTITY_PRIORITY_DEFAULTS = {
    "bedrooms": 2,
    "bathrooms": 1,
    "living_rooms": 1,
}

HIGH_FLOOR_DEFAULT = 3

QUANTITY_ADVANTAGE_RANGES = {
    "bedrooms": 2.0,
    "bathrooms": 2.0,
    "living_rooms": 2.0,
}

SPECIAL_FLOOR_TYPES = {
    "basement",
    "basement_range",
    "rooftop_addition",
    "whole_building",
}


def normalize_district(name: str) -> str:
    return DISTRICT_ALIASES.get(name, name)


def district_values(districts: list[str]) -> list[str]:
    """查詢用的行政區清單：同時帶上原始資料裡可能出現的別名。

    `SearchRequest` 已把別名正規化，這裡再把「別名」加回去，避免來源資料
    使用舊寫法時漏掉（例如 `南港區園區`）。
    """
    values = set(districts)
    for alias, canonical in DISTRICT_ALIASES.items():
        if canonical in districts:
            values.add(alias)
    return list(values)


class FurnitureCondition(BaseModel):
    label: str
    role: Literal["required", "preferred"]

    @field_validator("label")
    @classmethod
    def known_label(cls, value: str) -> str:
        if value not in FURNITURE:
            raise ValueError(f"未知家具：{value}")
        return value


class AmenityCondition(BaseModel):
    label: str
    role: Literal["required", "preferred"]

    @field_validator("label")
    @classmethod
    def known_label(cls, value: str) -> str:
        if value not in AMENITIES:
            raise ValueError(f"未知設備：{value}")
        return value


class MapBounds(BaseModel):
    """地圖可視範圍（矩形）。台北不跨 180 度經線，因此固定 west < east。"""

    north: float = Field(ge=-90, le=90)
    south: float = Field(ge=-90, le=90)
    east: float = Field(ge=-180, le=180)
    west: float = Field(ge=-180, le=180)

    model_config = {"extra": "forbid"}

    @model_validator(mode="after")
    def ordered(self):
        if self.north <= self.south:
            raise ValueError("地圖範圍的 north 必須大於 south")
        if self.east <= self.west:
            raise ValueError("地圖範圍的 east 必須大於 west")
        return self


class SearchRequest(BaseModel):
    rent_min: int | None = Field(default=None, ge=0)
    rent_max: int | None = Field(default=None, ge=0)
    rental_types: list[int] = Field(default_factory=list)
    districts: list[str] = Field(default_factory=list)
    bedrooms: int | None = Field(default=None, ge=0)
    living_rooms: int | None = Field(default=None, ge=0)
    bathrooms: int | None = Field(default=None, ge=0)
    area_min: float | None = Field(default=None, gt=0)
    area_max: float | None = Field(default=None, gt=0)
    furniture: list[FurnitureCondition] = Field(default_factory=list)
    amenities: list[AmenityCondition] = Field(default_factory=list)
    renovation_tiers: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list, max_length=5)
    # 助手專用：只保留距離某個 POI（`wow.place`）一定範圍內的房源。
    # 其他搜尋入口不會帶這些欄位，行為與原本相同。
    # near_place 是舊的單一地標欄位；near_places 可同時指定多個。
    near_place: str | None = Field(default=None, max_length=40)
    near_places: list[str] = Field(default_factory=list, max_length=5)
    near_distance_m: int = Field(default=500, ge=100, le=2000)
    near_match: Literal["all", "any"] = "all"
    # 房東自行刊登才有可信的最後修改時間。帶任一欄位時，搜尋範圍只包含
    # `wow.landlord_listing.updated_at` 可驗證的房東房源。
    updated_after: datetime.datetime | None = None
    updated_before: datetime.datetime | None = None
    sort_by: Literal["relevance", "updated_at_desc"] = "relevance"
    bounds: MapBounds | None = None
    page: int = Field(default=1, ge=1)
    # 18 可被 1、2、3 整除：前端結果卡片分別是手機 1 欄、平板 2 欄、桌機 3 欄，
    # 每頁筆數不是欄數的倍數時，最後一排右邊會留下空格。改動請保持 6 的倍數。
    page_size: int = Field(default=18, ge=1, le=50)

    @field_validator("renovation_tiers")
    @classmethod
    def known_tiers(cls, value: list[str]) -> list[str]:
        unknown = [tier for tier in value if tier not in RENOVATION_TIERS]
        if unknown:
            raise ValueError(f"未知裝潢等級：{unknown}")
        return list(dict.fromkeys(value))

    @field_validator("rental_types")
    @classmethod
    def known_kinds(cls, value: list[int]) -> list[int]:
        unknown = [kind for kind in value if kind not in KIND_LABELS]
        if unknown:
            raise ValueError(f"未知房屋類型：{unknown}")
        return value

    @field_validator("districts")
    @classmethod
    def known_districts(cls, value: list[str]) -> list[str]:
        normalized = [normalize_district(name) for name in value]
        unknown = [name for name in normalized if name not in DISTRICTS]
        if unknown:
            raise ValueError(f"未知行政區：{unknown}")
        return normalized

    @field_validator("near_place")
    @classmethod
    def clean_near_place(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None

    @field_validator("near_places")
    @classmethod
    def clean_near_places(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in value:
            keyword = item.strip()
            if keyword and keyword not in cleaned:
                cleaned.append(keyword[:40])
        return cleaned

    @field_validator("keywords")
    @classmethod
    def clean_keywords(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in value:
            keyword = item.strip()
            if keyword and keyword not in cleaned:
                cleaned.append(keyword[:40])
        return cleaned

    @field_validator("updated_after", "updated_before")
    @classmethod
    def normalize_updated_timezone(
        cls, value: datetime.datetime | None
    ) -> datetime.datetime | None:
        if value is not None and value.tzinfo is None:
            return value.replace(
                tzinfo=datetime.timezone(datetime.timedelta(hours=8))
            )
        return value

    @model_validator(mode="after")
    def valid_updated_range(self):
        if (
            self.updated_after is not None
            and self.updated_before is not None
            and self.updated_after > self.updated_before
        ):
            raise ValueError("updated_after 不可晚於 updated_before")
        return self

    @model_validator(mode="after")
    def fill_near_places(self):
        # 舊對話只存 near_place；轉成新欄位讓服務層統一處理。
        if not self.near_places and self.near_place:
            self.near_places = [self.near_place]
        return self


class PriorityCondition(BaseModel):
    key: str
    threshold: int | None = Field(default=None, ge=0, le=5000)

    model_config = {"extra": "forbid"}

    @field_validator("key")
    @classmethod
    def known_key(cls, value: str) -> str:
        if value not in PRIORITY_LABELS:
            raise ValueError(f"未知優先條件：{value}")
        return value

    @model_validator(mode="after")
    def valid_threshold(self):
        if self.key in DISTANCE_PRIORITY_OPTIONS:
            if self.threshold is None:
                return self
            if self.threshold not in DISTANCE_PRIORITY_OPTIONS[self.key]:
                allowed = "、".join(
                    str(value) for value in DISTANCE_PRIORITY_OPTIONS[self.key]
                )
                raise ValueError(
                    f"{PRIORITY_LABELS[self.key]}門檻必須是 {allowed} 公尺"
                )
            return self
        if self.key in ("elevator", "parking") and self.threshold is not None:
            raise ValueError(f"{PRIORITY_LABELS[self.key]}不需要門檻")
        if self.key == "area":
            if self.threshold is None:
                return self
            if self.threshold not in AREA_PRIORITY_OPTIONS:
                allowed = "、".join(str(value) for value in AREA_PRIORITY_OPTIONS)
                raise ValueError(
                    f"{PRIORITY_LABELS[self.key]}門檻必須是 {allowed} 坪"
                )
            return self
        if (
            self.key in ("bathrooms", "bedrooms", "living_rooms", "high_floor")
            and self.threshold is not None
            and self.threshold > 50
        ):
            raise ValueError(f"{PRIORITY_LABELS[self.key]}門檻不可超過 50")
        return self


class SearchPreferences(BaseModel):
    version: int = 1
    priorities: list[PriorityCondition] = Field(min_length=0, max_length=8)

    model_config = {"extra": "forbid"}

    @model_validator(mode="after")
    def valid_priorities(self):
        if self.version != 1:
            raise ValueError("不支援的偏好版本")
        keys = [item.key for item in self.priorities]
        if len(set(keys)) != len(keys):
            raise ValueError("優先條件不可重複")
        if "high_floor" in keys and "low_floor" in keys:
            raise ValueError("高樓層與低樓層不可同時選擇")
        return self


class RankedSearchRequest(BaseModel):
    criteria: SearchRequest
    preferences: SearchPreferences

    model_config = {"extra": "forbid"}


class CompareRequest(BaseModel):
    listing_ids: list[int] = Field(min_length=1, max_length=4)


class PersonalCompareRequest(CompareRequest):
    criteria: SearchRequest | None = None
