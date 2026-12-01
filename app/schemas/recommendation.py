from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ScoreKind(StrEnum):
    QUALITY = "quality"
    PERSONAL_MATCH = "personal_match"


class RequirementKey(StrEnum):
    PET_FRIENDLY = "pet_friendly"
    COOKING_ALLOWED = "cooking_allowed"
    BALCONY = "balcony"
    ELEVATOR = "elevator"
    AIR_CONDITIONING = "air_conditioning"
    WASHING_MACHINE = "washing_machine"
    REFRIGERATOR = "refrigerator"
    BED = "bed"
    WARDROBE = "wardrobe"
    PARKING = "parking"


class ScoreStatus(StrEnum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"


class Grade(StrEnum):
    POOR = "poor"
    FAIR = "fair"
    GOOD = "good"
    EXCELLENT = "excellent"


class EvidenceStatus(StrEnum):
    PRESENT = "present"
    NOT_SEEN_IN_PHOTO = "not_seen_in_photo"
    UNDETERMINED = "undetermined"
    NOT_APPLICABLE = "not_applicable"
    SERVICE_FAILED = "service_failed"


class RentComparisonStatus(StrEnum):
    AVAILABLE = "available"
    INSUFFICIENT_DATA = "insufficient_data"
    UNAVAILABLE = "unavailable"


class DataMode(StrEnum):
    DEMO = "demo"
    CRAWLER_EXPORT = "crawler_export"
    DATABASE = "database"


class ScoreResult(ContractModel):
    kind: ScoreKind
    status: ScoreStatus
    total_score: float | None = Field(default=None, ge=0, le=100)
    grade: Grade | None = None


class EvidenceItem(ContractModel):
    feature: str
    status: EvidenceStatus
    text_claim: str | None = None
    photo_urls: list[str] = Field(default_factory=list)
    confidence: float | None = Field(default=None, ge=0, le=1)
    explanation: str | None = None


class RentComparison(ContractModel):
    status: RentComparisonStatus
    listing_rent: int | None = Field(default=None, ge=0)
    median_rent: int | None = Field(default=None, ge=0)
    difference_from_median: int | None = None
    sample_count: int | None = Field(default=None, ge=0)
    group_description: str | None = None
    source_description: str | None = None


class ListingRecommendation(ContractModel):
    listing_id: int
    title: str | None = None
    rent: int | None = Field(default=None, ge=0)
    location: str | None = None
    address: str | None = None
    property_type: str | None = None
    layout_description: str | None = None
    size_description: str | None = None
    floor_description: str | None = None
    identity_text: str | None = None
    description: str | None = None
    facilities: list[str] = Field(default_factory=list)
    pet_text: str | None = None
    cook_text: str | None = None
    rental_period: str | None = None
    upload_text: str | None = None
    source: str
    source_url: str
    image_urls: list[str] = Field(default_factory=list)
    score: ScoreResult | None = None
    matched_requirements: list[RequirementKey] = Field(default_factory=list)
    unmet_requirements: list[RequirementKey] = Field(default_factory=list)
    unknown_requirements: list[RequirementKey] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)
    evidence: list[EvidenceItem] = Field(default_factory=list)
    rent_comparison: RentComparison | None = None


class RecommendationResponse(ContractModel):
    score_kind: ScoreKind
    data_mode: DataMode
    items: list[ListingRecommendation]
    total_count: int = Field(ge=0)
    selected_requirements: list[RequirementKey] = Field(default_factory=list)
    excluded_unmet_count: int = Field(default=0, ge=0)
    excluded_unknown_count: int = Field(default=0, ge=0)
    rent_filter_applied: bool = False
