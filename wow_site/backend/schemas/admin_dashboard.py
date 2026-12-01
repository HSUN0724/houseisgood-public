"""管理後台儀表板 API 的回應模型。

刻意全部是計數與時間，沒有任何會員或房東的個資——三種角色都看得到同一個
儀表板，因此不必再依角色過濾欄位。
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

FreshnessStatus = Literal["ok", "warn", "stale"]


class AdminListingStats(BaseModel):
    """房源數量。`active` 是搜尋看得到的筆數，也是品質指標的分母。"""

    total: int
    active: int
    new_today: int
    delisted_today: int
    new_7d: int


class AdminFreshnessItem(BaseModel):
    """一個批次流程的資料新鮮度。

    `last_at` 為 `None` 代表這個流程從未執行過，狀態一律視為 `stale`。
    """

    key: str
    label: str
    last_at: datetime | None
    age_hours: float | None
    warn_hours: int
    stale_hours: int
    status: FreshnessStatus


class AdminQualityItem(BaseModel):
    """上架中刊登缺少某項資料的筆數。"""

    key: str
    label: str
    count: int


class AdminMemberStats(BaseModel):
    users: int
    users_today: int
    active_7d: int
    sessions: int
    favorites: int
    conversations: int


class AdminLandlordStats(BaseModel):
    """房東送出的刊登，依狀態分組（沒有資料的狀態也會出現，值為 0）。"""

    by_status: dict[str, int]


class AdminSystemInfo(BaseModel):
    """資料庫與程式版本。

    `alembic_in_sync` 為 `False` 代表資料庫版本與程式碼的 migration 不一致
    （部署到一半、或有人手動改過），要在後台一眼看出來。
    """

    db_size_bytes: int
    alembic_current: str | None
    alembic_head: str | None
    alembic_in_sync: bool
    app_version: str
    environment: str


class AdminDashboardResponse(BaseModel):
    generated_at: datetime
    listings: AdminListingStats
    freshness: list[AdminFreshnessItem]
    quality: list[AdminQualityItem]
    members: AdminMemberStats
    landlord: AdminLandlordStats
    system: AdminSystemInfo


class AdminTrendPoint(BaseModel):
    """某一天的計數；沒有資料的日期也會出現（count=0）。"""

    date: str
    count: int


class AdminTrendsResponse(BaseModel):
    """近 N 天的每日趨勢（台北時間分日）。"""

    generated_at: datetime
    days: int
    new_listings: list[AdminTrendPoint]
    delisted: list[AdminTrendPoint]
    new_users: list[AdminTrendPoint]
    logins: list[AdminTrendPoint]


class AdminQualityListing(BaseModel):
    """品質清單的一筆（上架中的房源）。"""

    id: int
    title: str | None
    rent: int | None
    address: str | None
    district: str | None
    source_url: str | None


class AdminQualityListResponse(BaseModel):
    key: str
    label: str
    total: int
    page: int
    per_page: int
    pages: int
    items: list[AdminQualityListing]
