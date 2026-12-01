"""AI 助手的請求契約。"""

from __future__ import annotations

from pydantic import BaseModel, Field

from backend.schemas.search import SearchRequest


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    conversation_id: int | None = None
    message: str = Field(min_length=1, max_length=2000)
    listing_ids: list[int] | None = Field(default=None, min_length=1, max_length=4)
    criteria: SearchRequest | None = None


class RelaxRequest(BaseModel):
    conversation_id: int
    kind: str


class MoreRequest(BaseModel):
    conversation_id: int
    message_id: int
    page: int = Field(ge=2, le=1000)



# ---------------------------------------------------------------------------
# 回應
# ---------------------------------------------------------------------------

from datetime import datetime
from typing import Literal

from backend.schemas.listing import Card, Relaxation


class ConversationSummary(BaseModel):
    id: int
    title: str
    updated_at: datetime


class ConversationList(BaseModel):
    items: list[ConversationSummary]


class DistrictRentMedian(BaseModel):
    district: str
    median: int | None
    count: int


class RentalTypeRentMedian(BaseModel):
    rental_type: str
    median: int | None
    count: int


class EquipmentRentStats(BaseModel):
    equipment_status: Literal["有設備證據", "未確認有設備"]
    rental_type: str | None = None
    median: int | None
    count: int
    p25: int | None
    p75: int | None


class RentComparison(BaseModel):
    group_by: Literal["district", "rental_type", "equipment"] = "district"
    districts: list[str] = Field(default_factory=list)
    all_districts: int | None = None
    items: list[DistrictRentMedian | RentalTypeRentMedian | EquipmentRentStats]
    equipment: str | None = None
    equipment_label: str | None = None
    area_min: float | None = None
    area_max: float | None = None
    median_difference: int | None = None
    min_sample_count: int = 1
    rental_types: list[str]
    scope: str
    note: str


class StoredMessage(BaseModel):
    id: int
    role: str
    content: str
    cards: list[Card]
    comparison: list[Card] | None
    rent_comparison: RentComparison | None = None
    relaxations: list[Relaxation]
    cards_total: int


class ConversationDetail(BaseModel):
    id: int
    title: str
    messages: list[StoredMessage]


class ChatResult(BaseModel):
    conversation_id: int
    title: str
    messages: list[StoredMessage]


class MoreCardsResult(BaseModel):
    items: list[Card]
    total: int
    page: int
    page_size: int
