"""稽核紀錄 API 的回應模型。"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class AdminAuditEntry(BaseModel):
    id: int
    action: str
    #: 做這件事的管理員；CLI 或系統操作時為 None。
    admin_id: int | None
    admin_email: str | None
    target_type: str | None
    target_id: str | None
    detail: dict[str, Any] = Field(default_factory=dict)
    ip: str | None
    created_at: datetime


class AdminAuditPage(BaseModel):
    entries: list[AdminAuditEntry]
    total: int
    page: int
    per_page: int
    pages: int
