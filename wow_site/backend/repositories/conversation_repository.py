"""AI 助手的對話儲存（`wow.conversation` / `wow.conversation_message`）。"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.interaction import Conversation, ConversationMessage


class ConversationRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, user_id: int, title: str) -> Conversation:
        conversation = Conversation(user_id=user_id, title=title)
        self.session.add(conversation)
        self.session.flush()
        return conversation

    def get(self, conversation_id: int) -> Conversation | None:
        return self.session.get(Conversation, conversation_id)

    def list_for_user(self, user_id: int) -> list[Conversation]:
        return list(
            self.session.scalars(
                select(Conversation)
                .where(Conversation.user_id == user_id)
                .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
            )
        )

    def messages(self, conversation_id: int, limit: int | None = None) -> list[ConversationMessage]:
        stmt = (
            select(ConversationMessage)
            .where(ConversationMessage.conversation_id == conversation_id)
            .order_by(ConversationMessage.id)
        )
        rows = list(self.session.scalars(stmt))
        return rows[-limit:] if limit is not None else rows

    def get_message(self, message_id: int) -> ConversationMessage | None:
        return self.session.get(ConversationMessage, message_id)

    def recent_messages(
        self, conversation_id: int, limit: int = 20
    ) -> list[ConversationMessage]:
        """最近的 N 則，維持時間順序（長對話只送尾段給模型）。"""
        rows = list(
            self.session.scalars(
                select(ConversationMessage)
                .where(ConversationMessage.conversation_id == conversation_id)
                .order_by(ConversationMessage.id.desc())
                .limit(limit)
            )
        )
        return rows[::-1]

    def append(
        self,
        conversation: Conversation,
        user_content: str,
        reply: str,
        extras: dict,
    ) -> list[ConversationMessage]:
        user_message = ConversationMessage(
            conversation_id=conversation.id, role="user", content=user_content
        )
        assistant_message = ConversationMessage(
            conversation_id=conversation.id,
            role="assistant",
            content=reply,
            payload=extras,
        )
        self.session.add_all([user_message, assistant_message])
        conversation.updated_at = datetime.now(timezone.utc)
        self.session.commit()
        return [user_message, assistant_message]

    def save_context(self, conversation: Conversation, listing_ids: list[int]) -> None:
        conversation.context_ids = listing_ids
        conversation.updated_at = datetime.now(timezone.utc)
        self.session.commit()

    def delete(self, conversation: Conversation) -> None:
        self.session.delete(conversation)
        self.session.commit()
