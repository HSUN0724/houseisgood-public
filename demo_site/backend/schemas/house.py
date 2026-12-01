from typing import Literal

from pydantic import BaseModel, Field, model_validator


class HouseImageResponse(BaseModel):
    url: str
    thumbnail_url: str
    sort_order: int


class HouseCardResponse(BaseModel):
    house_id: str
    title: str
    rent: int
    pattern_text: str
    sqm_text: str
    full_address: str
    district: str | None = None
    cover_image_url: str | None = None


class HouseListResponse(BaseModel):
    items: list[HouseCardResponse]
    total: int
    limit: int
    offset: int


class HouseDetailResponse(BaseModel):
    house_id: str
    title: str
    rent: int
    kind: int
    pattern_text: str
    sqm_text: str
    floor_text: str
    full_address: str
    pet_text: str
    cook_text: str
    rental_period: str
    upload_text: str
    identity_text: str | None = None
    description: str
    images: list[HouseImageResponse] = Field(default_factory=list)


SortBy = Literal["newest", "rent_asc", "rent_desc"]


class HouseQuery(BaseModel):
    """列表查詢的值物件：篩選、排序與分頁，並集中說明預設值。"""

    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)
    district: str | None = None
    rent_min: int | None = Field(default=None, ge=0)
    rent_max: int | None = Field(default=None, ge=0)
    mrt: str | None = None
    sort: SortBy = "newest"

    @model_validator(mode="after")
    def _check_rent_range(self) -> "HouseQuery":
        if self.rent_min is not None and self.rent_max is not None and self.rent_min > self.rent_max:
            raise ValueError("rent_min must not exceed rent_max")
        return self
