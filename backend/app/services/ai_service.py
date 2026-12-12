from __future__ import annotations

import json
import logging
from collections.abc import AsyncGenerator
from typing import Any, Optional
from uuid import UUID

import httpx
from fastapi import HTTPException, UploadFile, status
from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.agent import AgentRunResult, NexaAgent
from app.core.config import get_settings
from app.models.conversation import Conversation
from app.models.user import User
from app.repositories.conversation_repository import ConversationRepository
from app.schemas.assistant import (
    AssistantChatResponse,
    ConversationDetailResponse,
    ConversationSummary,
    MessageResponse,
    ToolExecutionSummary,
    TranscriptionResponse,
)

logger = logging.getLogger(__name__)


class AIService:
    def __init__(
        self,
        session: AsyncSession,
        llm_client: Optional[AsyncOpenAI] = None,
    ) -> None:
        self.session = session
        self.conversations = ConversationRepository(session)
        self.settings = get_settings()
        self._llm_client = llm_client

    async def chat(
        self,
        user: User,
        *,
        message: str,
        conversation_id: Optional[UUID] = None,
    ) -> AssistantChatResponse:
        conv, history = await self._prepare_conversation(user, message, conversation_id)

        user_msg = await self.conversations.add_message(
            conversation=conv,
            user_id=user.id,
            role="user",
            content=message.strip(),
        )
        await self.session.commit()
        await self.session.refresh(user_msg)

        agent = NexaAgent(self.session, user, client=self._llm_client)
        try:
            run_result = await agent.run(history, message.strip())
        except RuntimeError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            )
        except Exception as exc:
            logger.exception("AI agent execution error: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"AI provider error: {exc}",
            )

        assistant_msg, tool_summaries = await self._persist_assistant_result(
            conv, user, run_result
        )
        return AssistantChatResponse(
            conversation_id=conv.id,
            conversation_title=conv.title,
            user_message=MessageResponse.model_validate(user_msg),
            assistant_message=MessageResponse.model_validate(assistant_msg),
            intents=run_result.intents,
            tool_executions=tool_summaries,
        )

    async def stream_chat(
        self,
        user: User,
        *,
        message: str,
        conversation_id: Optional[UUID] = None,
    ) -> AsyncGenerator[str, None]:
        """Yield Server-Sent Events (SSE) lines for streaming assistant chat."""
        conv, history = await self._prepare_conversation(user, message, conversation_id)

        user_msg = await self.conversations.add_message(
            conversation=conv,
            user_id=user.id,
            role="user",
            content=message.strip(),
        )
        await self.session.commit()
        await self.session.refresh(user_msg)

        yield _sse_event(
            "conversation",
            {
                "conversation_id": str(conv.id),
                "conversation_title": conv.title,
                "user_message": MessageResponse.model_validate(user_msg).model_dump(mode="json"),
            },
        )

        agent = NexaAgent(self.session, user, client=self._llm_client)
        final_result: Optional[AgentRunResult] = None
        try:
            async for ev in agent.stream_run(history, message.strip()):
                if ev["event"] == "final":
                    final_result = ev["data"]
                else:
                    yield _sse_event(ev["event"], ev["data"])
        except RuntimeError as exc:
            yield _sse_event("error", {"detail": str(exc)})
            return
        except Exception as exc:
            logger.exception("AI streaming error: %s", exc)
            yield _sse_event("error", {"detail": f"AI provider error: {exc}"})
            return

        if final_result is not None:
            assistant_msg, tool_summaries = await self._persist_assistant_result(
                conv, user, final_result
            )
            yield _sse_event(
                "done",
                {
                    "conversation_id": str(conv.id),
                    "conversation_title": conv.title,
                    "assistant_message": MessageResponse.model_validate(assistant_msg).model_dump(
                        mode="json"
                    ),
                    "intents": final_result.intents,
                    "tool_executions": [t.model_dump(mode="json") for t in tool_summaries],
                },
            )

    async def list_conversations(self, user_id: UUID) -> list[ConversationSummary]:
        rows = await self.conversations.list_conversations(user_id)
        return [
            ConversationSummary(
                id=conv.id,
                title=conv.title,
                last_message_at=conv.last_message_at,
                created_at=conv.created_at,
                message_count=msg_count,
                preview=preview,
            )
            for conv, msg_count, preview in rows
        ]

    async def get_conversation(
        self, user_id: UUID, conversation_id: UUID
    ) -> ConversationDetailResponse:
        conv = await self.conversations.get_by_id(
            user_id, conversation_id, include_messages=True
        )
        if conv is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation not found.",
            )
        return ConversationDetailResponse(
            id=conv.id,
            title=conv.title,
            last_message_at=conv.last_message_at,
            created_at=conv.created_at,
            messages=[MessageResponse.model_validate(m) for m in conv.messages],
        )

    async def delete_conversation(self, user_id: UUID, conversation_id: UUID) -> None:
        conv = await self.conversations.get_by_id(
            user_id, conversation_id, include_messages=False
        )
        if conv is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation not found.",
            )
        await self.conversations.delete_conversation(conv)
        await self.session.commit()

    async def transcribe_audio(self, file: UploadFile) -> TranscriptionResponse:
        """Fallback speech-to-text transcription using an OpenAI-compatible transcription API."""
        api_key = self.settings.transcription_api_key
        if not api_key:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "Server audio transcription fallback is not configured. "
                    "Set TRANSCRIPTION_API_KEY in backend/.env or use a browser with Web Speech API support."
                ),
            )

        audio_bytes = await file.read()
        if not audio_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded audio file is empty.",
            )
        if len(audio_bytes) > 25 * 1024 * 1024:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Audio file exceeds 25 MB limit.",
            )

        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(
                self.settings.transcription_api_url,
                headers={"Authorization": f"Bearer {api_key}"},
                files={
                    "file": (
                        file.filename or "recording.webm",
                        audio_bytes,
                        file.content_type or "audio/webm",
                    )
                },
                data={"model": self.settings.transcription_model},
            )
            if resp.status_code >= 400:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail=f"Transcription provider error ({resp.status_code}): {resp.text[:300]}",
                )
            data = resp.json()
            return TranscriptionResponse(
                text=str(data.get("text", "")).strip(),
                provider=self.settings.transcription_model,
            )

    async def _prepare_conversation(
        self, user: User, message: str, conversation_id: Optional[UUID]
    ) -> tuple[Conversation, list]:
        if conversation_id is not None:
            conv = await self.conversations.get_by_id(
                user.id, conversation_id, include_messages=False
            )
            if conv is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Conversation not found.",
                )
            history = await self.conversations.get_recent_messages(conv.id, limit=20)
            return conv, history

        title = _generate_title(message)
        conv = await self.conversations.create_conversation(user.id, title=title)
        await self.session.flush()
        return conv, []

    async def _persist_assistant_result(
        self, conv: Conversation, user: User, run_result: AgentRunResult
    ):
        tool_summaries = [
            ToolExecutionSummary(
                tool_call_id=t.tool_call_id,
                name=t.name,
                arguments=t.arguments,
                success=t.success,
                result=t.result,
                error=t.error,
            )
            for t in run_result.tool_executions
        ]
        tool_calls_payload = [
            {"id": t.tool_call_id, "name": t.name, "arguments": t.arguments}
            for t in tool_summaries
        ] or None
        tool_results_payload = [
            t.model_dump(mode="json") for t in tool_summaries
        ] or None

        assistant_msg = await self.conversations.add_message(
            conversation=conv,
            user_id=user.id,
            role="assistant",
            content=run_result.content,
            tool_calls=tool_calls_payload,
            tool_results=tool_results_payload,
            intents=run_result.intents,
            metadata_json={"model": run_result.model},
        )
        await self.session.commit()
        await self.session.refresh(assistant_msg)
        return assistant_msg, tool_summaries


def _generate_title(first_message: str) -> str:
    cleaned = " ".join(first_message.strip().split())
    if len(cleaned) <= 60:
        return cleaned or "New conversation"
    return cleaned[:57].rsplit(" ", 1)[0] + "..."


def _sse_event(event: str, payload: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, default=str)}\n\n"
