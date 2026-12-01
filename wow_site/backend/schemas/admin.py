"""管理後台 API 的請求與回應模型。"""

from __future__ import annotations

from pydantic import BaseModel, EmailStr, Field


class AdminLoginRequest(BaseModel):
    """管理員登入。錯誤一律回同一則訊息，不做欄位級提示。"""

    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class AdminInfo(BaseModel):
    """登入者可見的帳號資料；不含密碼雜湊或 session。"""

    id: int
    email: str
    display_name: str
    role: str
    # 前端只用來決定顯示哪些選單；真正的檢查在 API。
    permissions: list[str] = Field(default_factory=list)
    #: 必須先改密碼（新帳號、被重設、被強制變更）或密碼已過期。
    must_change_password: bool = False
    password_expired: bool = False


class AdminLoginResponse(BaseModel):
    success: bool = True
    message: str
    admin: AdminInfo


class AdminMeResponse(BaseModel):
    admin: AdminInfo


class AdminChangePasswordRequest(BaseModel):
    """自己變更密碼。"""

    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=1, max_length=200)
