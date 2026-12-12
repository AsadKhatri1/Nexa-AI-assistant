from __future__ import annotations

from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AssistantChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    conversation_id: Optional[UUID] = None
    stream: bool = False


class ToolExecutionSummary(BaseModel):
    tool_call_id: str
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    success: bool
    result: dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    conversation_id: UUID
    role: str
    content: str
    tool_calls: Optional[list[dict[str, Any]]] = None
    tool_results: Optional[list[dict[str, Any]]] = None
    intents: Optional[list[str]] = None
    created_at: datetime


class ConversationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    last_message_at: datetime
    created_at: datetime
    message_count: int = 0
    preview: Optional[str] = None


class ConversationDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    last_message_at: datetime
    created_at: datetime
    messages: list[MessageResponse]


class AssistantChatResponse(BaseModel):
    conversation_id: UUID
    conversation_title: str
    user_message: MessageResponse
    assistant_message: MessageResponse
    intents: list[str] = Field(default_factory=list)
    tool_executions: list[ToolExecutionSummary] = Field(default_factory=list)


class TranscriptionResponse(BaseModel):
    text: str
    provider: str
