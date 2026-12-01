"""房源卡片、明細、排名與比較的回應契約。

欄位與 `services/listing_service.py`、`services/search_service.py` 的輸出
一一對應；新增欄位時三處要一起改，`tests/test_api_contract.py` 會比對實際
回應與模型的欄位集合，漏改會直接失敗。
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# 房源卡片
# ---------------------------------------------------------------------------


class RenovationInfo(BaseModel):
    """照片推估的裝潢等級；confidence 為該等級的機率。"""

    tier: Literal["basic", "standard", "premium"]
    label: str
    confidence: float


class NearPlaceMatch(BaseModel):
    """房源附近某個地標的名稱與直線距離。"""

    name: str
    distance_m: int
    approximate: bool = False


class Card(BaseModel):
    source: Literal["591", "landlord"] = "591"
    updated_at: str | None = None
    analysis_status: Literal["pending", "done", "failed"] | None = None
    id: int
    title: str | None
    rent: int
    kind: int
    rental_type: str | None
    district: str
    area_ping: float | None
    bedrooms: int | None
    living_rooms: int | None
    bathrooms: int | None
    floor: int | None
    total_floor: int | None
    mrt_distance_m: int | None
    bus_distance_m: int | None = None
    image_url: str | None
    image_count: int | None = None
    source_url: str | None
    furniture: list[str]
    amenities: list[str]
    preferred_hits: int
    preferred_total: int
    preferred_matched: list[str]
    inferred: bool
    renovation: RenovationInfo | None = None
    # 助手「靠近某地標」查詢才有值；其他入口為 None/False。
    near_place_name: str | None = None
    near_place_distance_m: int | None = None
    near_place_approximate: bool = False
    # 多地標查詢時列出每一個符合的地標；舊欄位保留給既有前端。
    near_places: list[NearPlaceMatch] = Field(default_factory=list)
    delisted: bool = False


# ---------------------------------------------------------------------------
# 排名
# ---------------------------------------------------------------------------


class BasicRankItem(BaseModel):
    key: str
    label: str
    role: Literal["required", "preferred"]
    weight: float
    status: Literal["matched", "not_matched", "unknown", "na"]
    evidence: str


class BasicRank(BaseModel):
    score: float
    raw_score: float
    max_score: int
    selected_weight: float
    matched_weight: float
    coverage: float | None
    items: list[BasicRankItem]


class PriorityRankItem(BaseModel):
    rank: int
    key: str
    label: str
    weight: float
    max_score: float
    condition_score: float
    requirement_fit: float | None
    relative_advantage: float | None
    status: Literal["matched", "not_matched", "unknown", "na"]
    value: float | bool | None
    threshold: int | float | None
    median: float | None
    place_name: str | None = None
    evidence: list[str]


class PriorityRank(BaseModel):
    score: float
    raw_score: float
    max_score: int
    coverage: float
    unknown_keys: list[str]
    na_keys: list[str]
    items: list[PriorityRankItem]


class RankInfo(BaseModel):
    final_score: float
    basic_score: float
    priority_score: float
    basic: BasicRank
    priority: PriorityRank
    unknown: list[str]
    coverage: float
    reliable: bool


class RankedCard(Card):
    rank: RankInfo


class RankMeta(BaseModel):
    enabled: bool
    total: int
    candidate_total: int
    medians: dict[str, float | None]
    advantage_ranges: dict[str, float]
    unknown_total: int


# ---------------------------------------------------------------------------
# 搜尋
# ---------------------------------------------------------------------------


class Relaxation(BaseModel):
    kind: Literal["rent", "district", "rooms", "furniture", "renovation", "keyword", "place"]
    description: str
    criteria: dict


class SearchResponse(BaseModel):
    items: list[Card]
    total: int
    page: int
    page_size: int
    relaxations: list[Relaxation]


class RankedSearchResponse(BaseModel):
    items: list[RankedCard]
    total: int
    page: int
    page_size: int
    relaxations: list[Relaxation]
    rank_meta: RankMeta


class RentMedianResponse(BaseModel):
    median: int | None
    count: int


# ---------------------------------------------------------------------------
# 地圖
# ---------------------------------------------------------------------------


class MapMarker(BaseModel):
    """地圖標記：只帶畫標記與預覽卡需要的欄位，不含完整房源資料。"""

    id: int
    latitude: float
    longitude: float
    rent: int
    district: str
    area_ping: float | None
    rental_type: str | None
    image_url: str | None
    amenities: list[str]
    approximate: bool


class MapSearchResponse(BaseModel):
    markers: list[MapMarker]
    truncated: bool


# ---------------------------------------------------------------------------
# 明細
# ---------------------------------------------------------------------------


class Picture(BaseModel):
    position: int
    url: str | None


class MrtStationInfo(BaseModel):
    station_key: str | None
    name: str | None
    distance_m: int | None


class BusStopInfo(BaseModel):
    stop_uid: str | None
    name: str | None
    distance_m: int | None


class RadarCohort(BaseModel):
    label: str
    sample_size: int
    fallback: bool


class RadarAxis(BaseModel):
    key: str
    label: str
    value: float | None
    score: int | None
    better: Literal["higher", "lower"]


class RadarData(BaseModel):
    cohort: RadarCohort
    axes: list[RadarAxis]


class FurnitureEvidence(BaseModel):
    position: int
    confidence: float


class InferenceInfo(BaseModel):
    model: str
    inferred_at: str | None
    image_count: int


class LandlordContact(BaseModel):
    name: str
    phone: str
    role: Literal["landlord", "agent"]
    hours: str | None = None


class ListingDetail(Card):
    landlord_contact: LandlordContact | None = None
    listing_facilities: list[str] = Field(default_factory=list)
    review_status: Literal["unconfirmed", "confirmed", "stale"] | None = None
    equipment_facilities: list[str] = Field(default_factory=list)
    confirmed_facilities: list[str] | None = None
    description: str | None
    full_address: str | None
    latitude: float | None
    longitude: float | None
    approximate: bool = False
    upload_date: str | None
    rental_period: str | None
    deposit: str | None
    management_fee: str | None
    water_fee: str | None
    electricity_fee: str | None
    rent_includes: str | None
    service_fee: str | None
    parking_fee: str | None
    mrt_station: MrtStationInfo | None
    bus_stop: BusStopInfo | None
    radar: RadarData | None
    images: list[Picture]
    furniture_present: dict[str, bool]
    furniture_evidence: dict[str, list[FurnitureEvidence]] = Field(default_factory=dict)
    inference: InferenceInfo | None


# ---------------------------------------------------------------------------
# 比較
# ---------------------------------------------------------------------------


class HardCheck(BaseModel):
    key: str
    label: str
    status: Literal["pass", "unknown", "fail", "na"]
    evidence: str
    source: str


class HardResult(BaseModel):
    status: Literal["pass", "unknown", "fail", "none"]
    checks: list[HardCheck]


class QualityParts(BaseModel):
    space: int | None
    equipment: int | None


class Quality(BaseModel):
    score: int | None
    parts: QualityParts


class RentContext(BaseModel):
    per_ping: int | None
    cohort_percentile: int | None


class PersonalScores(BaseModel):
    traffic: int | None
    equipment: int | None
    space: int | None
    rent_burden: int | None


class PersonalItem(Card):
    scores: PersonalScores
    quality: Quality
    cohort: RadarCohort | None
    hard: HardResult
    rent_context: RentContext
    confirm: list[str]


class ExcludedDimension(BaseModel):
    key: str
    label: str
    reason: str
    listing_ids: list[int]


class RentSummary(BaseModel):
    min: int | None
    median: int | None
    max: int | None
    mixed_types: bool


class PersonalCompareResponse(BaseModel):
    items: list[PersonalItem]
    common_dimensions: list[str]
    excluded_dimensions: list[ExcludedDimension]
    rent_summary: RentSummary
    applied_criteria: dict | None
    rankable: bool


class CompareResponse(BaseModel):
    items: list[Card]


class FavoriteList(BaseModel):
    items: list[Card]
