"""房東表單契約；不接受會員 ID、刊登狀態或辨識結果。"""

from datetime import datetime
import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from backend.schemas.search import AMENITIES, DISTRICTS, city_of
from backend.detection.labels.house_zh import HOUSE_ZH

MAX_IMAGES = 20
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_TOTAL_BYTES = 30 * 1024 * 1024
IMAGE_TYPES = {"image/jpeg": ("JPEG", "jpg"), "image/png": ("PNG", "png"), "image/webp": ("WEBP", "webp")}
LISTING_FACILITIES = {
    key: AMENITIES[key] for key in (
        "has_washing_machine", "has_refrigerator", "has_tv", "has_air_conditioner",
        "has_water_heater", "has_internet", "has_cable", "has_gas",
        "has_bed", "has_wardrobe", "has_sofa",
    )
}
LISTING_FACILITIES.update({"table": "桌子", "chair": "椅子"})
REVIEW_FACILITIES = tuple(dict.fromkeys([*LISTING_FACILITIES.values(), *HOUSE_ZH.values(), "電梯", "陽台"]))
LIVING_AMENITIES = {
    "mrt": "捷運", "bus": "公車", "train": "火車站", "convenience_store": "超商",
    "supermarket": "超市", "market": "傳統市場", "school": "學校", "park": "公園", "hospital": "醫院",
}
# 與既有交通、學區統計分開，明確標記為房東自填，未經系統驗證。
LANDLORD_LIVING_CATEGORY = "landlord_living"
LANDLORD_LIVING_NOTES_CATEGORY = "landlord_living_notes"
LANDLORD_TRANSIT_CATEGORY = "landlord_transit"
LANDLORD_TERMS_CATEGORY = "landlord_terms"
RENT_INCLUDES = ("水費", "電費", "管理費", "網路", "第四台", "瓦斯費", "清潔費")


class LandlordTerms(BaseModel):
    rent_includes: list[str] = Field(default_factory=list, max_length=8)
    water_fee_method: Literal["台水繳費", "平分帳單", "費用另計", "其他"] | None = None
    electricity_fee_method: Literal["台電繳費", "平分帳單", "費用另計", "其他"] | None = None
    publish_contact: bool = False

    @field_validator("rent_includes")
    @classmethod
    def valid_rent_includes(cls, value):
        if any(item not in (*RENT_INCLUDES, "無") for item in value):
            raise ValueError("包含不支援的租金包含項目")
        if "無" in value and any(item != "無" for item in value):
            raise ValueError("租金包含的「無」不可與其他項目同時選取")
        return list(dict.fromkeys(value))

    @model_validator(mode="after")
    def valid_water_fee(self):
        if "水費" in self.rent_includes and self.water_fee_method is not None:
            raise ValueError("水費已含於租金時，不可另設水費計算方式")
        if "電費" in self.rent_includes and self.electricity_fee_method is not None:
            raise ValueError("電費已含於租金時，不可另設電費計算方式")
        return self


def landlord_terms(house) -> LandlordTerms:
    """沿用 house_text 的房東專用 JSON；舊房源沒有公開同意時不揭露聯絡資料。"""
    for item in house.texts:
        if item.category == LANDLORD_TERMS_CATEGORY:
            try:
                return LandlordTerms.model_validate_json(item.line_text)
            except ValueError:
                return LandlordTerms()
    return LandlordTerms()


class NearbyTransit(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    type: Literal["mrt", "bus", "train"]
    station_name: str = Field(min_length=1, max_length=100)


class LandlordForm(LandlordTerms):
    rent_includes: list[str] = Field(min_length=1, max_length=8)

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    request_key: UUID
    title: str = Field(min_length=1, max_length=100)
    kind: Literal[1, 2, 3, 4]
    city: Literal["台北市", "臺北市", "新北市"] | None = None
    district: str
    address: str = Field(min_length=1, max_length=200)
    floor: int = Field(ge=1, le=100)
    total_floor: int | None = Field(default=None, ge=1, le=100)
    area_ping: float = Field(gt=0, le=500, allow_inf_nan=False)
    bedrooms: int = Field(ge=0, le=30)
    living_rooms: int = Field(ge=0, le=30)
    bathrooms: int = Field(ge=0, le=30)
    balcony_count: int = Field(ge=0, le=20)
    has_elevator: bool
    rent: int = Field(gt=0, le=10_000_000)
    deposit: int = Field(ge=0, le=100_000_000)
    management_fee: int = Field(ge=0, le=10_000_000)
    rental_period_months: int = Field(ge=1, le=120)
    facilities: list[str] = Field(default_factory=list, max_length=13)
    cooking_allowed: bool
    pet_allowed: bool
    rental_subsidy: bool
    description: str = Field(default="", max_length=10000)
    additional_notes: str = Field(default="", max_length=5000)
    contact_name: str = Field(min_length=1, max_length=100)
    contact_phone: str = Field(min_length=8, max_length=40)
    contact_role: Literal["landlord", "agent"] = "landlord"
    contact_hours: str = Field(default="", max_length=200)
    living_amenities: list[str] = Field(default_factory=list, max_length=9)
    living_notes: str = Field(default="", max_length=2000)
    nearby_transit: list[NearbyTransit] = Field(default_factory=list, max_length=20)
    # 陣列第一項為封面；existing:N 是自己的原照片，new:N 是本次 files 的索引。
    image_order: list[str] = Field(min_length=1, max_length=MAX_IMAGES)

    @field_validator("district")
    @classmethod
    def valid_district(cls, value):
        if value not in DISTRICTS:
            raise ValueError("行政區必須是台北市或新北市的行政區")
        return value

    @field_validator("contact_phone")
    @classmethod
    def valid_contact_phone(cls, value):
        value = re.sub(r"[\s()\-]", "", value)
        if value.startswith("+886"):
            value = "0" + value[4:]
        if not re.fullmatch(r"(?:09[0-9]{8}|0[2-8][0-9]{7,8})", value):
            raise ValueError("請輸入有效的台灣手機或市話，可含 +886、空白、括號或連字號")
        return value

    @field_validator("living_amenities")
    @classmethod
    def valid_living_amenities(cls, value):
        if any(item not in LIVING_AMENITIES for item in value):
            raise ValueError("包含不支援的生活機能項目")
        return list(dict.fromkeys(value))

    @field_validator("facilities")
    @classmethod
    def valid_facilities(cls, value):
        if any(item not in LISTING_FACILITIES for item in value):
            raise ValueError("包含不支援的刊登設備")
        return list(dict.fromkeys(value))

    @field_validator("image_order")
    @classmethod
    def valid_order(cls, value):
        if len(value) != len(set(value)) or any(not re.fullmatch(r"(?:existing|new):[0-9]{1,3}", item) for item in value):
            raise ValueError("照片順序無效或重複")
        return value

    @model_validator(mode="after")
    def valid_floor(self):
        if self.total_floor is not None and self.floor > self.total_floor:
            raise ValueError("出租樓層不能高於建築總樓層")
        if self.city is not None and self.city.replace("臺", "台") != city_of(self.district):
            raise ValueError("縣市與行政區不符")
        self.city = city_of(self.district)
        if "管理費" in self.rent_includes and self.management_fee != 0:
            raise ValueError("管理費已含於租金時，額外管理費金額須為 0")
        if self.address.startswith(("台北市", "臺北市", "新北市")):
            raise ValueError("地址只需填寫行政區之後的路名及門牌")
        return self


class LandlordImage(BaseModel):
    sort_order: int
    url: str


class LandlordDetail(BaseModel):
    house_id: int
    status: Literal["unpublished", "published", "withdrawn"]
    analysis_status: Literal["pending", "done", "failed"]
    form: LandlordForm
    images: list[LandlordImage]
    created_at: datetime
    updated_at: datetime


class LandlordSummaryForm(BaseModel):
    title: str
    district: str
    rent: int


class LandlordSummary(BaseModel):
    """清單與操作結果不回傳聯絡資料；編輯時另取自己的單筆完整資料。"""
    house_id: int
    status: Literal["unpublished", "published", "withdrawn"]
    analysis_status: Literal["pending", "done", "failed"]
    form: LandlordSummaryForm
    images: list[LandlordImage]


class LandlordList(BaseModel):
    items: list[LandlordSummary]


class EquipmentReviewForm(BaseModel):
    model_config = ConfigDict(extra="forbid")

    facilities: list[str] = Field(max_length=len(REVIEW_FACILITIES))
    snapshot: str = Field(pattern=r"^[0-9a-f]{64}$")

    @field_validator("facilities")
    @classmethod
    def valid_review_facilities(cls, value):
        if any(item not in REVIEW_FACILITIES for item in value):
            raise ValueError("包含不支援的設備選項")
        return list(dict.fromkeys(value))


class EquipmentReviewDetection(BaseModel):
    label: str
    confidence: float
    box: list[float]


class EquipmentReviewImage(BaseModel):
    sort_order: int
    url: str
    status: Literal["pending", "done", "failed"]
    detections: list[EquipmentReviewDetection]


class EquipmentReview(BaseModel):
    house_id: int
    analysis_status: Literal["pending", "done", "failed"]
    analysis_enabled: bool
    analysis_run_id: str | None
    options: list[str]
    listing_facilities: list[str]
    detected_facilities: list[str]
    confirmed_facilities: list[str] | None
    review_status: Literal["unconfirmed", "confirmed", "stale"]
    snapshot: str
    images: list[EquipmentReviewImage]
    message: str | None = None


class EnvironmentEvidence(BaseModel):
    url: str


class EnvironmentPart(BaseModel):
    status: Literal["pending", "running", "done", "failed"]
    tier: Literal["basic", "standard", "premium"] | None = None
    confirmed: bool = False
    evidence: list[EnvironmentEvidence] = Field(default_factory=list)
    message: str | None = None


class EnvironmentAnalysis(BaseModel):
    enabled: bool
    equipment_status: Literal["pending", "running", "done", "failed"]
    renovation: EnvironmentPart
    bathroom: EnvironmentPart
