from fastapi import APIRouter

from backend.schemas.search import (
    AMENITIES,
    BASIC_ITEM_WEIGHTS,
    DISTRICTS,
    FURNITURE,
    KIND_LABELS,
    RENOVATION_TIERS,
)


router = APIRouter(prefix="/meta", tags=["meta"])


@router.get("")
def listing_meta() -> dict:
    """搜尋頁的固定選項（房屋類型、行政區、家具與設備）。"""
    return {
        "districts": list(DISTRICTS),
        "rental_types": {str(code): label for code, label in KIND_LABELS.items()},
        "furniture": FURNITURE,
        "amenities": AMENITIES,
        "renovation_tiers": RENOVATION_TIERS,
        "basic_item_keys": list(BASIC_ITEM_WEIGHTS),
    }
