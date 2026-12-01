"""會員互動資料：收藏與 AI 助手的對話。

這些是本站自己擁有的資料，屬於 `wow` schema，由 alembic 管理。
房源本身在 `lateterm`／`wow.house`，這裡只存 `listing_id`，刻意不建立跨
schema 的外鍵——來源資料會整表重建，外鍵會讓同步失敗。
"""

from __future__ import annotations

import datetime

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.persistence.db.base import Base


class Favorite(Base):
    """會員收藏的房源。"""

    __tablename__ = "favorite"
    __table_args__ = (
        # 列出某會員的收藏時走這個索引（依加入時間新到舊）。
        Index("ix_favorite_user_created", "user_id", "created_at"),
    )

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("wow.users.user_id", ondelete="CASCADE"),
        primary_key=True,
    )
    listing_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Conversation(Base):
    """AI 助手的一輪對話。"""

    __tablename__ = "conversation"

    id: Mapped[int] = mapped_column(Integer, Identity(always=False), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("wow.users.user_id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(80), nullable=False)
    # 助手最近一次搜尋的房源 id，讓「比較前兩間」這類指令有上下文。
    context_ids: Mapped[list[int]] = mapped_column(
        ARRAY(BigInteger), nullable=False, server_default=text("'{}'::bigint[]")
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (Index("ix_conversation_user_updated", "user_id", "updated_at"),)


class ConversationMessage(Base):
    """對話中的單則訊息（含助手回傳的房源卡片）。"""

    __tablename__ = "conversation_message"

    id: Mapped[int] = mapped_column(Integer, Identity(always=False), primary_key=True)
    conversation_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("wow.conversation.id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        Index("ix_conversation_message_conversation_id", "conversation_id"),
    )
