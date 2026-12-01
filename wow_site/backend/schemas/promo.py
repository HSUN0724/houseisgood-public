"""推廣輪播 API 的請求與回應模型。"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class PromoSlideOut(BaseModel):
    """前台輪播需要的欄位。"""

    id: int
    title: str
    #: 沒有圖（只填網址且抓不到分享圖）時為 null，前台顯示文字卡片。
    image_url: str | None
    description: str | None
    link_url: str | None


class PromoList(BaseModel):
    slides: list[PromoSlideOut]


class PromoAdminInfo(PromoSlideOut):
    """後台列表多了排序、啟用與刊登期間。"""

    sort_order: int
    enabled: bool
    starts_at: datetime | None
    ends_at: datetime | None
    created_at: datetime
    updated_at: datetime


class PromoAdminList(BaseModel):
    slides: list[PromoAdminInfo]


class PromoCreateForm(BaseModel):
    """multipart 的 `payload` 欄位（圖片另放在 `image`，可省略）。

    沒附圖片時 `link_url` 必須是外部網址，標題留空就用對方網站的標題。
    """

    title: str = Field(default="", max_length=100)
    description: str | None = Field(default=None, max_length=200)
    link_url: str | None = Field(default=None, max_length=500)
    enabled: bool = True
    starts_at: datetime | None = None
    ends_at: datetime | None = None


class PromoUpdateRequest(BaseModel):
    """只送要改的欄位；`description`、`link_url`、`starts_at`、`ends_at` 送 null 代表清除。

    標題可以改成空字串（前台會用網域或「推薦活動」當替代文字），但不能送 null。
    """

    title: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=200)
    link_url: str | None = Field(default=None, max_length=500)
    enabled: bool | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None


class PromoMoveRequest(BaseModel):
    direction: Literal["up", "down"]
