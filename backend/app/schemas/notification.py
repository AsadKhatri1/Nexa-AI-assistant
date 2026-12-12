from __future__ import annotations

from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    task_id: Optional[UUID] = None
    type: str
    channel: str
    title: str
    message: str
    scheduled_for: Optional[datetime] = None
    sent_at: Optional[datetime] = None
    status: str
    is_read: bool
    read_at: Optional[datetime] = None
    retry_count: int
    max_retries: int
    last_error: Optional[str] = None
    delivery_attempts: list[dict[str, Any]] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class NotificationListResponse(BaseModel):
    items: list[NotificationResponse]
    total: int
    unread_count: int
    page: int
    page_size: int
    total_pages: int


class PushSubscriptionKeys(BaseModel):
    p256dh: str = Field(min_length=10, max_length=512)
    auth: str = Field(min_length=8, max_length=512)


class PushSubscriptionCreate(BaseModel):
    endpoint: str = Field(min_length=10, max_length=2048)
    keys: PushSubscriptionKeys
    user_agent: Optional[str] = Field(default=None, max_length=512)


class PushSubscriptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    endpoint: str
    user_agent: Optional[str] = None
    is_active: bool
    last_used_at: Optional[datetime] = None
    created_at: datetime


class VapidPublicKeyResponse(BaseModel):
    public_key: Optional[str] = None
    configured: bool
