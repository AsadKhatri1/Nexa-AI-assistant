from __future__ import annotations

from datetime import date, datetime, time
from typing import Generic, Optional, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.task import TaskPriority, TaskStatus
from app.utils.datetime_utils import is_valid_timezone

T = TypeVar("T")


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    total_pages: int


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    description: Optional[str] = Field(default=None, max_length=5000)
    due_date: Optional[date] = None
    due_time: Optional[time] = None
    timezone: Optional[str] = Field(default=None, max_length=64)
    priority: TaskPriority = TaskPriority.MEDIUM
    status: TaskStatus = TaskStatus.PENDING
    recurrence_rule: Optional[str] = Field(default=None, max_length=255)
    reminder_enabled: bool = True
    reminder_offset_minutes: Optional[int] = Field(default=None, ge=0, le=10080)

    @field_validator("timezone")
    @classmethod
    def validate_tz(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not is_valid_timezone(v):
            raise ValueError(f"Invalid IANA timezone: {v}")
        return v


class TaskUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    description: Optional[str] = Field(default=None, max_length=5000)
    due_date: Optional[date] = None
    due_time: Optional[time] = None
    clear_due_date: bool = False
    timezone: Optional[str] = Field(default=None, max_length=64)
    priority: Optional[TaskPriority] = None
    status: Optional[TaskStatus] = None
    recurrence_rule: Optional[str] = Field(default=None, max_length=255)
    reminder_enabled: Optional[bool] = None
    reminder_offset_minutes: Optional[int] = Field(default=None, ge=0, le=10080)

    @field_validator("timezone")
    @classmethod
    def validate_tz(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not is_valid_timezone(v):
            raise ValueError(f"Invalid IANA timezone: {v}")
        return v


class TaskReschedule(BaseModel):
    due_date: date
    due_time: Optional[time] = None
    timezone: Optional[str] = Field(default=None, max_length=64)
    reminder_offset_minutes: Optional[int] = Field(default=None, ge=0, le=10080)

    @field_validator("timezone")
    @classmethod
    def validate_tz(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not is_valid_timezone(v):
            raise ValueError(f"Invalid IANA timezone: {v}")
        return v


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    title: str
    description: Optional[str] = None
    due_date: Optional[date] = None
    due_time: Optional[time] = None
    due_at: Optional[datetime] = None
    timezone: str
    priority: TaskPriority
    status: TaskStatus
    recurrence_rule: Optional[str] = None
    reminder_enabled: bool
    reminder_offset_minutes: Optional[int] = None
    completed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    is_overdue: bool = False
    next_reminder_at: Optional[datetime] = None


class TaskCompleteResponse(BaseModel):
    task: TaskResponse
    next_occurrence: Optional[TaskResponse] = None
