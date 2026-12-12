from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.dependencies import get_current_user
from app.core.rate_limit import rate_limit_dependency
from app.db.session import get_db
from app.models.user import User
from app.schemas.assistant import (
    AssistantChatRequest,
    AssistantChatResponse,
    ConversationDetailResponse,
    ConversationSummary,
    TranscriptionResponse,
)
from app.schemas.auth import MessageResponse
from app.services.ai_service import AIService

router = APIRouter(prefix="/assistant", tags=["AI Assistant"])
settings = get_settings()
assistant_rate_limit = rate_limit_dependency(
    "assistant", limit=settings.assistant_rate_limit_per_minute
)


@router.post(
    "/chat",
    response_model=AssistantChatResponse,
    dependencies=[Depends(assistant_rate_limit)],
)
async def chat_with_assistant(
    payload: AssistantChatRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    service = AIService(session)
    if payload.stream:
        return StreamingResponse(
            service.stream_chat(
                current_user,
                message=payload.message,
                conversation_id=payload.conversation_id,
            ),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )
    return await service.chat(
        current_user,
        message=payload.message,
        conversation_id=payload.conversation_id,
    )


@router.get("/conversations", response_model=list[ConversationSummary])
async def list_conversations(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[ConversationSummary]:
    service = AIService(session)
    return await service.list_conversations(current_user.id)


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailResponse)
async def get_conversation(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> ConversationDetailResponse:
    service = AIService(session)
    return await service.get_conversation(current_user.id, conversation_id)


@router.delete("/conversations/{conversation_id}", response_model=MessageResponse)
async def delete_conversation(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> MessageResponse:
    service = AIService(session)
    await service.delete_conversation(current_user.id, conversation_id)
    return MessageResponse(message="Conversation deleted successfully.")


@router.post(
    "/transcribe",
    response_model=TranscriptionResponse,
    dependencies=[Depends(assistant_rate_limit)],
)
async def transcribe_voice(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> TranscriptionResponse:
    _ = current_user
    service = AIService(session)
    return await service.transcribe_audio(file)
