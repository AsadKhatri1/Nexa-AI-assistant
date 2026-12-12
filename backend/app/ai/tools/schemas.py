from __future__ import annotations

from datetime import date, time
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.task import TaskPriority, TaskStatus


# ---- Task Tool Input Schemas ----

class CreateTaskInput(BaseModel):
    title: str = Field(min_length=1, max_length=255, description="Short, actionable title for the task.")
    description: Optional[str] = Field(default=None, max_length=5000, description="Optional details or context for the task.")
    due_date: Optional[date] = Field(default=None, description="Local due date in YYYY-MM-DD format.")
    due_time: Optional[time] = Field(default=None, description="Local due time in HH:MM or HH:MM:SS 24-hour format.")
    priority: TaskPriority = Field(default=TaskPriority.MEDIUM, description="Task priority: low, medium, high, or urgent.")
    recurrence_rule: Optional[str] = Field(
        default=None,
        description="Optional recurrence rule: daily, weekdays, weekly, biweekly, monthly, yearly, or RFC 5545 FREQ=...",
    )
    reminder_enabled: bool = Field(default=True, description="Whether to schedule a reminder notification.")
    reminder_offset_minutes: Optional[int] = Field(
        default=None,
        ge=0,
        le=10080,
        description="Minutes before deadline to send reminder. Omit to use the user's default preference.",
    )
    allow_duplicate: bool = Field(
        default=False,
        description="Set to true only if the user explicitly wants to create a duplicate task.",
    )


class GetTasksInput(BaseModel):
    status: Optional[TaskStatus] = Field(default=None, description="Filter by task status.")
    priority: Optional[TaskPriority] = Field(default=None, description="Filter by priority.")
    due_date: Optional[date] = Field(default=None, description="Filter tasks due on a specific YYYY-MM-DD date.")
    overdue: bool = Field(default=False, description="If true, return only overdue tasks.")
    upcoming: bool = Field(default=False, description="If true, return only upcoming active tasks.")
    search: Optional[str] = Field(default=None, max_length=200, description="Search query matching task title or description.")
    limit: int = Field(default=20, ge=1, le=50, description="Maximum number of tasks to return.")


class GetTaskByIdInput(BaseModel):
    task_id: UUID = Field(description="UUID of the task to retrieve.")


class UpdateTaskInput(BaseModel):
    task_id: UUID = Field(description="UUID of the task to update.")
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    description: Optional[str] = Field(default=None, max_length=5000)
    due_date: Optional[date] = Field(default=None, description="Updated local due date (YYYY-MM-DD).")
    due_time: Optional[time] = Field(default=None, description="Updated local due time (HH:MM).")
    priority: Optional[TaskPriority] = None
    status: Optional[TaskStatus] = None
    recurrence_rule: Optional[str] = None
    reminder_enabled: Optional[bool] = None
    reminder_offset_minutes: Optional[int] = Field(default=None, ge=0, le=10080)


class CompleteTaskInput(BaseModel):
    task_id: UUID = Field(description="UUID of the task to mark as completed.")


class DeleteTaskInput(BaseModel):
    task_id: UUID = Field(description="UUID of the task to permanently delete.")


class RescheduleTaskInput(BaseModel):
    task_id: UUID = Field(description="UUID of the task to reschedule.")
    due_date: date = Field(description="New local due date in YYYY-MM-DD format.")
    due_time: Optional[time] = Field(default=None, description="New local due time in HH:MM 24-hour format.")
    reminder_offset_minutes: Optional[int] = Field(
        default=None,
        ge=0,
        le=10080,
        description="Optional new reminder offset in minutes before deadline.",
    )


class GetUpcomingTasksInput(BaseModel):
    days: int = Field(default=7, ge=1, le=90, description="Lookahead window in days (default 7).")
    limit: int = Field(default=20, ge=1, le=50, description="Maximum number of upcoming tasks to return.")


# ---- Note Tool Input Schemas ----

class CreateNoteInput(BaseModel):
    title: str = Field(min_length=1, max_length=255, description="Clear, descriptive title for the note.")
    content: str = Field(min_length=1, max_length=50000, description="Full note content preserving the user's information.")
    summary: Optional[str] = Field(default=None, max_length=2000, description="Optional concise summary of the note.")
    category: Optional[str] = Field(default=None, max_length=100, description="Optional category (e.g. Work, Client, Personal, Ideas).")
    tags: list[str] = Field(default_factory=list, description="Relevant lowercase tags for filtering.")
    is_pinned: bool = Field(default=False, description="Pin important notes to the top.")


class GetNotesInput(BaseModel):
    category: Optional[str] = Field(default=None, description="Filter notes by category.")
    tag: Optional[str] = Field(default=None, description="Filter notes by tag.")
    pinned_only: bool = Field(default=False, description="If true, return only pinned notes.")
    limit: int = Field(default=20, ge=1, le=50, description="Maximum number of notes to return.")


class SearchNotesInput(BaseModel):
    query: str = Field(min_length=1, max_length=200, description="Full-text search query to find matching notes.")
    category: Optional[str] = Field(default=None, description="Optional category filter.")
    tag: Optional[str] = Field(default=None, description="Optional tag filter.")
    limit: int = Field(default=15, ge=1, le=50)


class UpdateNoteInput(BaseModel):
    note_id: UUID = Field(description="UUID of the note to update.")
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    content: Optional[str] = Field(default=None, min_length=1, max_length=50000)
    summary: Optional[str] = Field(default=None, max_length=2000)
    category: Optional[str] = Field(default=None, max_length=100)
    tags: Optional[list[str]] = None
    is_pinned: Optional[bool] = None


class DeleteNoteInput(BaseModel):
    note_id: UUID = Field(description="UUID of the note to delete.")


# ---- General Tool Input Schemas ----

class GetCurrentDatetimeInput(BaseModel):
    timezone_override: Optional[str] = Field(
        default=None,
        description="Optional IANA timezone override; defaults to the user's configured timezone.",
    )


class GetUserPreferencesInput(BaseModel):
    include_channels: Literal[True] = Field(
        default=True,
        description="Return user timezone, default reminder offset, and notification channel settings.",
    )
