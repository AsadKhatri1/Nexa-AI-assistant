from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.conversation import Conversation, Message


class ConversationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_conversation(self, user_id: UUID, title: str = "New conversation") -> Conversation:
        conv = Conversation(
            user_id=user_id,
            title=title[:255],
            last_message_at=datetime.now(timezone.utc),
        )
        self.session.add(conv)
        await self.session.flush()
        return conv

    async def get_by_id(
        self,
        user_id: UUID,
        conversation_id: UUID,
        *,
        include_messages: bool = True,
    ) -> Optional[Conversation]:
        stmt = select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id,
        )
        if include_messages:
            stmt = stmt.options(selectinload(Conversation.messages))
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_conversations(
        self,
        user_id: UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[tuple[Conversation, int, Optional[str]]]:
        stmt = (
            select(Conversation)
            .where(Conversation.user_id == user_id)
            .order_by(desc(Conversation.last_message_at))
            .offset(offset)
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        conversations = list(result.scalars().all())
        enriched: list[tuple[Conversation, int, Optional[str]]] = []
        for conv in conversations:
            count_stmt = select(func.count(Message.id)).where(
                Message.conversation_id == conv.id
            )
            msg_count = int((await self.session.execute(count_stmt)).scalar_one() or 0)
            last_msg_stmt = (
                select(Message.content)
                .where(Message.conversation_id == conv.id)
                .order_by(desc(Message.created_at))
                .limit(1)
            )
            preview = (await self.session.execute(last_msg_stmt)).scalar_one_or_none()
            if preview and len(preview) > 120:
                preview = preview[:117] + "..."
            enriched.append((conv, msg_count, preview))
        return enriched

    async def add_message(
        self,
        *,
        conversation: Conversation,
        user_id: UUID,
        role: str,
        content: str,
        tool_calls: Optional[list[dict[str, Any]]] = None,
        tool_results: Optional[list[dict[str, Any]]] = None,
        intents: Optional[list[str]] = None,
        metadata_json: Optional[dict[str, Any]] = None,
    ) -> Message:
        now = datetime.now(timezone.utc)
        message = Message(
            conversation_id=conversation.id,
            user_id=user_id,
            role=role,
            content=content,
            tool_calls=tool_calls,
            tool_results=tool_results,
            intents=intents,
            metadata_json=metadata_json,
        )
        conversation.last_message_at = now
        self.session.add(message)
        self.session.add(conversation)
        await self.session.flush()
        return message

    async def get_recent_messages(
        self, conversation_id: UUID, limit: int = 20
    ) -> list[Message]:
        stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(desc(Message.created_at))
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        messages = list(result.scalars().all())
        messages.reverse()
        return messages

    async def delete_conversation(self, conversation: Conversation) -> None:
        await self.session.delete(conversation)
        await self.session.flush()
