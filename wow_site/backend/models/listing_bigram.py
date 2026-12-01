"""關鍵字查詢用的 bigram 索引（`wow.listing_bigram`）。

`title` 與 `description` 的 `ILIKE '%X%'` 要掃完整張表（43 MB 的 TOAST
欄位，實測 500 ms）。這裡把每筆 listing 的相異二字組合先算好，查詢時用
GIN 的 `@>` 取交集：

* 2 字關鍵字：bigram 交集就是精確結果（不需再 ILIKE）。
* 3 字以上：bigram 只是必要條件（超集），再用 ILIKE 驗證那幾千筆。

兩個欄位分開取 bigram（不串接），避免產生跨欄位的假組合；比對前一律
轉小寫，與 `ILIKE` 的語意一致。1 字關鍵字無法用 bigram，仍走原本的
`ILIKE`。

`listing_id` 對應 `lateterm.listing.id`，刻意**不設外鍵**：`lateterm`
由同步腳本整表覆蓋。
"""

from __future__ import annotations

from sqlalchemy import BigInteger, Index, Text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from backend.persistence.db.base import Base


class ListingBigram(Base):
    __tablename__ = "listing_bigram"
    __table_args__ = (
        Index("ix_listing_bigram_gin", "bigrams", postgresql_using="gin"),
    )

    listing_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    # 相異二字組合（小寫）；取自 title 與 description，兩欄分開計算。
    bigrams: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
