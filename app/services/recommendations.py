import json
import os
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.exc import SQLAlchemyError

from app.models import Listing
from app.models.database import SessionLocal
from app.schemas import (
    DataMode,
    ListingRecommendation,
    RecommendationResponse,
    RequirementKey,
    RentComparison,
    RentComparisonStatus,
    ScoreKind,
    ScoreResult,
    ScoreStatus,
)

from app.s3_storage import get_listing_image_urls

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEMO_DATA_PATH = PROJECT_ROOT / "data" / "demo_listings.json"
KIND_LABELS = {
    1: "整層住家",
    2: "獨立套房",
    3: "分租套房",
    4: "雅房",
    8: "車位",
    24: "其他",
}
PROPERTY_KIND_IDS = {
    "整層住家": 1,
    "獨立套房": 2,
    "分租套房": 3,
    "雅房": 4,
}
REQUIREMENT_TERMS = {
    RequirementKey.BALCONY: ("陽台", "露台"),
    RequirementKey.ELEVATOR: ("電梯",),
    RequirementKey.AIR_CONDITIONING: ("冷氣", "空調"),
    RequirementKey.WASHING_MACHINE: ("洗衣機",),
    RequirementKey.REFRIGERATOR: ("冰箱",),
    RequirementKey.BED: ("床",),
    RequirementKey.WARDROBE: ("衣櫃", "衣橱"),
    RequirementKey.PARKING: ("車位", "停車位"),
}
REQUIREMENT_NEGATIONS = (
    "沒有",
    "無",
    "不含",
    "不提供",
    "未提供",
    "不可",
    "不能",
    "禁止",
    "禁用",
    "不接受",
    "不允許",
)


class DatasetError(RuntimeError):
    pass


class CrawlerListing(BaseModel):
    model_config = ConfigDict(extra="ignore")

    source_listing_id: int
    title: str | None = None
    source_url: str | None = None
    pattern_text: str | None = None
    identity_text: str | None = None
    rent: int | None = Field(default=None, ge=0)
    sqm_text: str | None = None
    floor_text: str | None = None
    source: str | int | None = None
    kind: int | None = None
    images: list[str] = Field(default_factory=list)
    description: str | None = None
    full_address: str | None = None
    facility_text: list[str] = Field(default_factory=list)
    pet_text: str | None = None
    cook_text: str | None = None
    rental_period: str | None = None
    upload_text: str | None = None


def _configured_dataset() -> tuple[Path, DataMode]:
    configured_path = os.getenv("RENTAL_LISTINGS_PATH")
    if configured_path:
        return Path(configured_path).expanduser(), DataMode.CRAWLER_EXPORT
    return DEMO_DATA_PATH, DataMode.DEMO


def _read_crawler_export(path: Path) -> list[dict[str, Any]]:
    try:
        content = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise DatasetError("無法讀取設定的房源資料檔") from exc

    try:
        parsed = json.loads(content)
    except json.JSONDecodeError as exc:
        raise DatasetError("設定的房源資料檔不是有效的 JSON") from exc

    if not isinstance(parsed, list):
        raise DatasetError("房源資料最外層必須是 JSON 陣列")
    if not all(isinstance(item, dict) for item in parsed):
        raise DatasetError("房源資料每筆都必須是 JSON 物件")
    return parsed


def _matching_text(value: Any) -> str:
    text = str(value or "")
    try:
        repaired = text.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return text.casefold()
    if any("\u4e00" <= character <= "\u9fff" for character in repaired):
        return repaired.casefold()
    return text.casefold()


def _requirement_status(
    listing: CrawlerListing,
    requirement: RequirementKey,
) -> bool | None:
    if requirement in (
        RequirementKey.PET_FRIENDLY,
        RequirementKey.COOKING_ALLOWED,
    ):
        field_value = (
            listing.pet_text
            if requirement == RequirementKey.PET_FRIENDLY
            else listing.cook_text
        )
        terms = (
            ("養寵物", "養寵", "寵物", "寵")
            if requirement == RequirementKey.PET_FRIENDLY
            else ("開伙", "開火", "煮飯")
        )
        yes_terms = (
            ("可養", "可以養", "可寵", "接受寵物")
            if requirement == RequirementKey.PET_FRIENDLY
            else ("可開伙", "可以開伙", "可開火", "可以開火")
        )
        no_terms = (
            ("不可養", "不可以養", "禁寵", "不接受寵物", "不可寵", "禁止養寵")
            if requirement == RequirementKey.PET_FRIENDLY
            else ("不可開伙", "不可開火", "不可以開伙", "禁止開伙", "禁開伙")
        )
        text = _matching_text(field_value)
        description = _matching_text(listing.description)
        source_text = " ".join(value for value in (text, description) if value)
        if not source_text:
            return None
        if any(term in source_text for term in no_terms):
            return False
        if any(term in source_text for term in yes_terms):
            return True
        for term in terms:
            if any(f"{negative}{term}" in source_text for negative in REQUIREMENT_NEGATIONS):
                return False
        return None

    terms = REQUIREMENT_TERMS[requirement]
    facilities = " ".join(_matching_text(item)
                          for item in listing.facility_text)
    listing_text = " ".join(
        _matching_text(value)
        for value in (listing.title, listing.description)
    )
    positive_facility_terms = tuple(_matching_text(item)
                                    for item in listing.facility_text)
    positive_text = f"{facilities} {listing_text}"
    for term in terms:
        if any(
            f"{negative}{term}" in positive_text
            for negative in REQUIREMENT_NEGATIONS
        ):
            return False
    if any(
        term in facility
        for term in terms
        for facility in positive_facility_terms
    ):
        return True
    if any(term in listing_text for term in terms):
        return True
    return None


def _to_recommendation(
    raw: dict[str, Any],
    requirements: list[RequirementKey] | None = None,
) -> ListingRecommendation:
    try:
        listing = CrawlerListing.model_validate(raw)
    except ValidationError as exc:
        raise DatasetError(
            f"房源資料格式錯誤：{exc.error_count()} 個欄位驗證失敗"
        ) from exc

    source = str(listing.source or "591")
    source_url = listing.source_url
    if not source_url and source == "591":
        source_url = f"https://rent.591.com.tw/{listing.source_listing_id}"
    if not source_url:
        raise DatasetError(
            f"房源 {listing.source_listing_id} 缺少來源網址"
        )

    selected_requirements = requirements or []
    matched_requirements = []
    unmet_requirements = []
    unknown_requirements = []
    for requirement in selected_requirements:
        status = _requirement_status(listing, requirement)
        if status is True:
            matched_requirements.append(requirement)
        elif status is False:
            unmet_requirements.append(requirement)
        else:
            unknown_requirements.append(requirement)

    return ListingRecommendation(
        listing_id=listing.source_listing_id,
        title=listing.title,
        rent=listing.rent,
        location=listing.full_address,
        address=listing.full_address,
        property_type=KIND_LABELS.get(listing.kind) or listing.pattern_text,
        layout_description=listing.pattern_text,
        size_description=listing.sqm_text,
        floor_description=listing.floor_text,
        identity_text=listing.identity_text,
        description=listing.description,
        facilities=listing.facility_text,
        pet_text=listing.pet_text,
        cook_text=listing.cook_text,
        rental_period=listing.rental_period,
        upload_text=listing.upload_text,
        source=source,
        source_url=source_url,
        image_urls=listing.images,
        score=ScoreResult(
            kind=(
                ScoreKind.PERSONAL_MATCH
                if selected_requirements
                else ScoreKind.QUALITY
            ),
            status=ScoreStatus.UNAVAILABLE,
        ),
        matched_requirements=matched_requirements,
        unmet_requirements=unmet_requirements,
        unknown_requirements=unknown_requirements,
        rent_comparison=RentComparison(
            status=RentComparisonStatus.INSUFFICIENT_DATA,
            listing_rent=listing.rent,
            sample_count=0,
        ),
    )


def _recommendations_from_database(
    *,
    search: str | None,
    location: str | None,
    property_type: str | None,
    requirements: list[RequirementKey],
    min_rent: int | None,
    max_rent: int | None,
    limit: int,
) -> RecommendationResponse:
    filters = []
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                Listing.title.ilike(pattern),
                Listing.pattern_text.ilike(pattern),
                Listing.full_address.ilike(pattern),
                Listing.description.ilike(pattern),
            )
        )
    if location and location.strip():
        location_term = location.strip()
        if location_term.endswith("區"):
            location_term = location_term[:-1]
        location_pattern = f"%{location_term}%"
        filters.append(
            or_(
                Listing.full_address.ilike(location_pattern),
                Listing.title.ilike(location_pattern),
            )
        )
    if property_type and property_type.strip():
        kind_id = PROPERTY_KIND_IDS.get(property_type.strip())
        type_filter = Listing.pattern_text.ilike(f"%{property_type.strip()}%")
        if kind_id is not None:
            type_filter = or_(Listing.kind == kind_id, type_filter)
        filters.append(type_filter)
    if min_rent is not None:
        filters.append(Listing.rent >= min_rent)
    if max_rent is not None:
        filters.append(Listing.rent <= max_rent)

    try:
        with SessionLocal() as session:
            count_stmt = select(func.count()).select_from(Listing)
            rows_stmt = select(Listing).order_by(Listing.id.desc())
            if filters:
                count_stmt = count_stmt.where(*filters)
                rows_stmt = rows_stmt.where(*filters)
            matching_filter_count = session.scalar(count_stmt) or 0
            if not requirements:
                rows_stmt = rows_stmt.limit(limit)
            rows = session.scalars(rows_stmt).all()
            evaluated_items = [
                _to_recommendation(
                    {
                        "source_listing_id": row.fk_source_listing_id,
                        "title": row.title,
                        "source_url": row.source_url,
                        "pattern_text": row.pattern_text,
                        "identity_text": row.identity_text,
                        "rent": row.rent,
                        "sqm_text": row.sqm_text,
                        "floor_text": row.floor_text,
                        "full_address": row.full_address,
                        "source": row.source,
                        "kind": row.kind,
                        "facility_text": row.facility_text or [],
                        "pet_text": row.pet_text,
                        "cook_text": row.cook_text,
                        "rental_period": row.rental_period,
                        "upload_text": row.upload_text,
                        "images": get_listing_image_urls(
                            source=row.source,
                            source_listing_id=row.fk_source_listing_id,
                        ),
                    },
                    requirements,
                )
                for row in rows
            ]
    except SQLAlchemyError as exc:
        raise DatasetError("房源資料庫查詢失敗，請確認資料庫服務與 migration 狀態") from exc

    excluded_unmet_count = sum(
        bool(item.unmet_requirements) for item in evaluated_items
    )
    excluded_unknown_count = sum(
        not item.unmet_requirements and bool(item.unknown_requirements)
        for item in evaluated_items
    )
    items = [
        item
        for item in evaluated_items
        if not item.unmet_requirements and not item.unknown_requirements
    ]
    if requirements:
        total_count = len(items)
        items = items[:limit]
    else:
        total_count = matching_filter_count
    return RecommendationResponse(
        score_kind=(
            ScoreKind.PERSONAL_MATCH if requirements else ScoreKind.QUALITY
        ),
        data_mode=DataMode.DATABASE,
        items=items[:limit],
        total_count=total_count,
        selected_requirements=requirements,
        excluded_unmet_count=excluded_unmet_count,
        excluded_unknown_count=excluded_unknown_count,
        rent_filter_applied=min_rent is not None or max_rent is not None,
    )


def get_recommendations(
    *,
    search: str | None = None,
    location: str | None = None,
    property_type: str | None = None,
    requirements: list[RequirementKey] | None = None,
    min_rent: int | None = None,
    max_rent: int | None = None,
    limit: int = 20,
) -> RecommendationResponse:
    selected_requirements = requirements or []
    data_source = os.getenv("RENTAL_DATA_SOURCE", "database").casefold()
    if data_source == "database":
        return _recommendations_from_database(
            search=search,
            location=location,
            property_type=property_type,
            requirements=selected_requirements,
            min_rent=min_rent,
            max_rent=max_rent,
            limit=limit,
        )
    if data_source != "file":
        raise DatasetError(
            "RENTAL_DATA_SOURCE 僅支援 database 或 file"
        )

    data_path, data_mode = _configured_dataset()
    raw_listings = _read_crawler_export(data_path)

    if search:
        term = search.casefold().strip()
        if term:
            raw_listings = [
                raw
                for raw in raw_listings
                if term
                in " ".join(
                    str(raw.get(field) or "")
                    for field in ("title", "pattern_text", "full_address", "description")
                ).casefold()
            ]

    if location and location.strip():
        term = location.strip().casefold()
        if term.endswith("區"):
            term = term[:-1]
        raw_listings = [
            raw
            for raw in raw_listings
            if term
            in " ".join(
                str(raw.get(field) or "")
                for field in ("full_address", "title")
            ).casefold()
        ]
    if property_type and property_type.strip():
        term = property_type.strip().casefold()
        raw_listings = [
            raw
            for raw in raw_listings
            if term
            in " ".join(
                (
                    str(raw.get("pattern_text") or ""),
                    KIND_LABELS.get(raw.get("kind"), ""),
                )
            ).casefold()
        ]

    if min_rent is not None:
        raw_listings = [
            raw for raw in raw_listings
            if raw.get("rent") is not None and int(raw["rent"]) >= min_rent
        ]
    if max_rent is not None:
        raw_listings = [
            raw for raw in raw_listings
            if raw.get("rent") is not None and int(raw["rent"]) <= max_rent
        ]

    evaluated_items = [
        _to_recommendation(raw, selected_requirements)
        for raw in raw_listings
    ]
    excluded_unmet_count = sum(
        bool(item.unmet_requirements) for item in evaluated_items
    )
    excluded_unknown_count = sum(
        not item.unmet_requirements and bool(item.unknown_requirements)
        for item in evaluated_items
    )
    items = [
        item
        for item in evaluated_items
        if not item.unmet_requirements and not item.unknown_requirements
    ]
    total_count = len(items)
    return RecommendationResponse(
        score_kind=(
            ScoreKind.PERSONAL_MATCH
            if selected_requirements
            else ScoreKind.QUALITY
        ),
        data_mode=data_mode,
        items=items[:limit],
        total_count=total_count,
        selected_requirements=selected_requirements,
        excluded_unmet_count=excluded_unmet_count,
        excluded_unknown_count=excluded_unknown_count,
        rent_filter_applied=min_rent is not None or max_rent is not None,
    )
