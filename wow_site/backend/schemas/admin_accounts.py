"""管理員管理 API 的請求與回應模型。"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field


class AdminAccountInfo(BaseModel):
    """管理員帳號（不含密碼雜湊）。"""

    id: int
    email: str
    display_name: str
    role: str
    #: `A` 啟用、`I` 停用、`L` 鎖定中。
    status: str
    #: 尚未改過一次性密碼時為 true。
    must_change_password: bool
    password_expires_at: datetime | None
    last_login_at: datetime | None
    created_at: datetime


class AdminAccountList(BaseModel):
    admins: list[AdminAccountInfo]


class AdminAccountCreateRequest(BaseModel):
    email: EmailStr
    display_name: str = Field(min_length=1, max_length=50)
    role: Literal["super_admin", "operator", "reviewer"]


class AdminAccountUpdateRequest(BaseModel):
    """只開放改角色與啟停；其他欄位（Email、名稱）請重建帳號。"""

    role: Literal["super_admin", "operator", "reviewer"] | None = None
    enabled: bool | None = None


class AdminAccountWithPassword(BaseModel):
    """建立或重設密碼的結果。

    `initial_password` 只回這一次，資料庫仍只存 Argon2 雜湊；沒抄下來就只能
    再重設一次。
    """

    admin: AdminAccountInfo
    initial_password: str
