"""Repository 的契約層（Protocol）。

**界線聲明（重要）**：此協定的方法回傳 SQLAlchemy ORM 實體（例如
``HouseRaw``）。因此它的用途是「契約文件 + 靜態型別檢查」，**不具更換
持久化技術的能力**——任何替代實作仍必須產出相同的 ORM 物件。

更換資料庫（SQLite → PostgreSQL）並不需要這個協定：repository 只使用
``select`` / ``func.count()`` / ``group_by`` / ``limit`` / ``offset`` 等
可攜建構，SQLAlchemy 本身就是那層抽象。

換框架／換 ORM（例如改走 raw SQL、或其他 ORM）時再考慮真正的 DTO 解耦。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:  # pragma: no cover - 僅供型別檢查
    from backend.models.house import HouseRaw
    from backend.schemas.house import HouseQuery


class HouseRepositoryProtocol(Protocol):
    def get_detail(self, house_id: str) -> "HouseRaw | None": ...

    def search(self, q: "HouseQuery") -> "list[tuple[HouseRaw, str | None]]": ...

    def count(self, q: "HouseQuery") -> int: ...

    def cover_urls(self, house_ids: "list[str]") -> "dict[str, str]": ...

    def districts(self) -> "list[tuple[str, int]]": ...

    def mrt_buckets(self) -> "list[tuple[str, int]]": ...

    def add(self, row: "HouseRaw") -> None: ...

    def image_url(self, house_id: str, sort_order: int) -> "str | None": ...
