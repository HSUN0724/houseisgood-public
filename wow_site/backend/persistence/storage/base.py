"""物件儲存的抽象。

圖片等二進位檔不放進關聯式資料庫，而是存在物件儲存（本專案為 SeaweedFS）；
資料庫只保存物件 key（`wow.house_image.storage_key`）。此模組定義儲存體介面，
讓 service 依賴抽象而非 boto3——與 `persistence/db` 的 `UnitOfWork` 同一原則。

設計見 `docs/design/storage.md`。
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable


class ObjectStorageError(RuntimeError):
    """物件儲存存取失敗（連線、權限、物件不存在等）。"""


@runtime_checkable
class ObjectStorage(Protocol):
    """物件儲存的最小介面。

    ``key`` 為 bucket 內的路徑，例如 ``591/12345/0.jpg``；不含 bucket 名稱。
    """

    def put(self, key: str, data: bytes, content_type: str) -> None:
        """寫入物件（同名 key 覆蓋，故可重複執行）。"""
        ...

    def get(self, key: str) -> bytes:
        """讀取物件；不存在或存取失敗時拋出 ``ObjectStorageError``。"""
        ...

    def delete(self, key: str) -> None:
        """刪除物件；物件不存在不視為錯誤（idempotent）。"""
        ...

    def url(self, key: str) -> str:
        """回傳物件的公開網址（純字串組裝，不含任何業務判斷）。"""
        ...
