from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator

from app.schemas.assistant import ConversationSummary
from app.schemas.note import NoteResponse
from app.schemas.notification import NotificationResponse
from app.schemas.task import TaskResponse
from app.utils.datetime_utils import is_valid_timezone


class DashboardStats(BaseModel):
    total_pending_tasks: int
    tasks_due_today: int
    overdue_tasks: int
    completed_tasks: int
    total_notes: int
    unread_notifications: int


class DashboardSummaryResponse(BaseModel):
    greeting: str
    today_date: str
    timezone: str
    stats: DashboardStats
    due_today_tasks: list[TaskResponse]
    overdue_tasks_list: list[TaskResponse]
    upcoming_tasks: list[TaskResponse]
    recent_notes: list[NoteResponse]
    recent_conversations: list[ConversationSummary]
    upcoming_reminders: list[NotificationResponse]


class UserSettingsResponse(BaseModel):
    full_name: str
    email: str
    avatar_url: Optional[str] = None
    timezone: str
    default_reminder_minutes: int
    in_app_notifications_enabled: bool
    push_notifications_enabled: bool
    email_notifications_enabled: bool
    vapid_configured: bool
    smtp_configured: bool
    push_subscriptions_count: int = 0


class UserSettingsUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=1, max_length=150)
    avatar_url: Optional[str] = Field(default=None, max_length=512)
    timezone: Optional[str] = Field(default=None, max_length=64)
    default_reminder_minutes: Optional[int] = Field(default=None, ge=0, le=10080)
    in_app_notifications_enabled: Optional[bool] = None
    push_notifications_enabled: Optional[bool] = None
    email_notifications_enabled: Optional[bool] = None

    @field_validator("timezone")
    @classmethod
    def validate_tz(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not is_valid_timezone(v):
            raise ValueError(f"Invalid IANA timezone: {v}")
        return v
