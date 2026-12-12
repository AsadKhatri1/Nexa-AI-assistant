from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Optional, Type

from fastapi import HTTPException
from pydantic import BaseModel, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.tools.schemas import (
    CompleteTaskInput,
    CreateNoteInput,
    CreateTaskInput,
    DeleteNoteInput,
    DeleteTaskInput,
    GetCurrentDatetimeInput,
    GetNotesInput,
    GetTaskByIdInput,
    GetTasksInput,
    GetUpcomingTasksInput,
    GetUserPreferencesInput,
    RescheduleTaskInput,
    SearchNotesInput,
    UpdateNoteInput,
    UpdateTaskInput,
)
from app.models.user import User
from app.repositories.task_repository import TaskRepository
from app.schemas.note import NoteCreate, NoteUpdate
from app.schemas.task import TaskCreate, TaskReschedule, TaskUpdate
from app.services.note_service import NoteService
from app.services.task_service import TaskService
from app.utils.datetime_utils import combine_local_to_utc, get_zone, utc_to_local


@dataclass
class ToolSpec:
    name: str
    description: str
    input_model: Type[BaseModel]
    intent: str


@dataclass
class ToolResult:
    tool_call_id: str
    name: str
    arguments: dict[str, Any]
    success: bool
    result: dict[str, Any]
    error: Optional[str]
    intent: str


TOOL_SPECS: dict[str, ToolSpec] = {
    # Task tools
    "create_task": ToolSpec(
        name="create_task",
        description="Create a new task for the user with optional due date, due time, priority, recurrence, and automatic reminder scheduling.",
        input_model=CreateTaskInput,
        intent="CREATE_TASK",
    ),
    "get_tasks": ToolSpec(
        name="get_tasks",
        description="List or search the user's tasks with filters for status, priority, due_date, overdue, upcoming, or keyword search.",
        input_model=GetTasksInput,
        intent="GET_TASKS",
    ),
    "get_task_by_id": ToolSpec(
        name="get_task_by_id",
        description="Retrieve detailed information about a single task by its UUID.",
        input_model=GetTaskByIdInput,
        intent="GET_TASKS",
    ),
    "update_task": ToolSpec(
        name="update_task",
        description="Update properties of an existing task (title, description, due date/time, priority, status, recurrence, reminder). Automatically updates its reminder.",
        input_model=UpdateTaskInput,
        intent="UPDATE_TASK",
    ),
    "complete_task": ToolSpec(
        name="complete_task",
        description="Mark a task as completed, cancel pending reminders, and create the next occurrence if the task is recurring.",
        input_model=CompleteTaskInput,
        intent="COMPLETE_TASK",
    ),
    "delete_task": ToolSpec(
        name="delete_task",
        description="Permanently delete a task and cancel any pending reminders for it.",
        input_model=DeleteTaskInput,
        intent="DELETE_TASK",
    ),
    "reschedule_task": ToolSpec(
        name="reschedule_task",
        description="Reschedule an existing task to a new due date and optional due time, automatically replacing its scheduled reminder.",
        input_model=RescheduleTaskInput,
        intent="UPDATE_TASK",
    ),
    "get_upcoming_tasks": ToolSpec(
        name="get_upcoming_tasks",
        description="Get active tasks scheduled in the upcoming days ordered chronologically.",
        input_model=GetUpcomingTasksInput,
        intent="GET_TASKS",
    ),
    # Notes tools
    "create_note": ToolSpec(
        name="create_note",
        description="Save a new personal note with a generated title, full content, optional summary, category, and tags. Rejects sensitive secrets.",
        input_model=CreateNoteInput,
        intent="CREATE_NOTE",
    ),
    "get_notes": ToolSpec(
        name="get_notes",
        description="List the user's saved notes with optional category, tag, or pinned filters.",
        input_model=GetNotesInput,
        intent="SEARCH_NOTES",
    ),
    "search_notes": ToolSpec(
        name="search_notes",
        description="Search across the user's notes by keyword or phrase using full-text search.",
        input_model=SearchNotesInput,
        intent="SEARCH_NOTES",
    ),
    "update_note": ToolSpec(
        name="update_note",
        description="Update an existing note's title, content, summary, category, tags, or pin status.",
        input_model=UpdateNoteInput,
        intent="UPDATE_NOTE",
    ),
    "delete_note": ToolSpec(
        name="delete_note",
        description="Permanently delete a note by its UUID.",
        input_model=DeleteNoteInput,
        intent="DELETE_NOTE",
    ),
    # General tools
    "get_current_datetime": ToolSpec(
        name="get_current_datetime",
        description="Get the current date, time, day of week, and UTC offset in the user's timezone.",
        input_model=GetCurrentDatetimeInput,
        intent="GENERAL_CONVERSATION",
    ),
    "get_user_preferences": ToolSpec(
        name="get_user_preferences",
        description="Retrieve the user's timezone, default reminder offset minutes, and enabled notification channels.",
        input_model=GetUserPreferencesInput,
        intent="GENERAL_CONVERSATION",
    ),
}


def get_openai_tool_definitions() -> list[dict[str, Any]]:
    """Return OpenAI / OpenRouter compatible function tool schemas."""
    definitions: list[dict[str, Any]] = []
    for spec in TOOL_SPECS.values():
        schema = spec.input_model.model_json_schema()
        schema.pop("title", None)
        definitions.append(
            {
                "type": "function",
                "function": {
                    "name": spec.name,
                    "description": spec.description,
                    "parameters": schema,
                },
            }
        )
    return definitions


class ToolExecutor:
    """Validates and executes AI tool calls strictly scoped to the authenticated user."""

    def __init__(self, session: AsyncSession, user: User) -> None:
        self.session = session
        self.user = user
        self.task_service = TaskService(session)
        self.task_repo = TaskRepository(session)
        self.note_service = NoteService(session)

    async def execute(
        self, tool_call_id: str, name: str, raw_arguments: dict[str, Any]
    ) -> ToolResult:
        spec = TOOL_SPECS.get(name)
        if spec is None:
            return ToolResult(
                tool_call_id=tool_call_id,
                name=name,
                arguments=raw_arguments,
                success=False,
                result={},
                error=f"Unknown tool '{name}'.",
                intent="GENERAL_CONVERSATION",
            )

        try:
            validated = spec.input_model.model_validate(raw_arguments)
        except ValidationError as exc:
            return ToolResult(
                tool_call_id=tool_call_id,
                name=name,
                arguments=raw_arguments,
                success=False,
                result={},
                error=f"Validation error: {exc.errors()}",
                intent=spec.intent,
            )

        intent = spec.intent
        if name == "get_tasks" and getattr(validated, "search", None):
            intent = "SEARCH_TASKS"

        handler: Callable[[Any], Awaitable[dict[str, Any]]] = getattr(self, f"_handle_{name}")
        try:
            payload = await handler(validated)
            return ToolResult(
                tool_call_id=tool_call_id,
                name=name,
                arguments=validated.model_dump(mode="json"),
                success=True,
                result=payload,
                error=None,
                intent=intent,
            )
        except HTTPException as exc:
            return ToolResult(
                tool_call_id=tool_call_id,
                name=name,
                arguments=validated.model_dump(mode="json"),
                success=False,
                result={},
                error=str(exc.detail),
                intent=intent,
            )
        except Exception as exc:
            return ToolResult(
                tool_call_id=tool_call_id,
                name=name,
                arguments=validated.model_dump(mode="json"),
                success=False,
                result={},
                error=f"Tool execution failed: {exc}",
                intent=intent,
            )

    def _format_task_for_ai(self, task_dict: dict[str, Any]) -> dict[str, Any]:
        tz_name = task_dict.get("timezone") or self.user.timezone
        if task_dict.get("due_at"):
            due_dt = datetime.fromisoformat(str(task_dict["due_at"]))
            task_dict["due_local"] = utc_to_local(due_dt, tz_name).strftime(
                "%Y-%m-%d %I:%M %p %Z"
            )
        if task_dict.get("next_reminder_at"):
            rem_dt = datetime.fromisoformat(str(task_dict["next_reminder_at"]))
            task_dict["reminder_local"] = utc_to_local(rem_dt, tz_name).strftime(
                "%Y-%m-%d %I:%M %p %Z"
            )
        return task_dict

    async def _handle_create_task(self, inp: CreateTaskInput) -> dict[str, Any]:
        tz_name = self.user.timezone or "UTC"
        candidate_due_at = combine_local_to_utc(inp.due_date, inp.due_time, tz_name)
        if not inp.allow_duplicate:
            existing = await self.task_repo.find_potential_duplicate(
                self.user.id, inp.title, candidate_due_at
            )
            if existing is not None:
                existing_resp = self.task_service._to_response(existing, self.user)
                return {
                    "duplicate_detected": True,
                    "message": "An active task with the same title and due time already exists.",
                    "existing_task": self._format_task_for_ai(
                        existing_resp.model_dump(mode="json")
                    ),
                }

        created = await self.task_service.create_task(
            self.user,
            TaskCreate(
                title=inp.title,
                description=inp.description,
                due_date=inp.due_date,
                due_time=inp.due_time,
                timezone=tz_name,
                priority=inp.priority,
                recurrence_rule=inp.recurrence_rule,
                reminder_enabled=inp.reminder_enabled,
                reminder_offset_minutes=inp.reminder_offset_minutes,
            ),
        )
        return {
            "task": self._format_task_for_ai(created.model_dump(mode="json")),
        }

    async def _handle_get_tasks(self, inp: GetTasksInput) -> dict[str, Any]:
        page = await self.task_service.list_tasks(
            self.user,
            status_filter=inp.status.value if inp.status else None,
            priority=inp.priority.value if inp.priority else None,
            due_date_filter=inp.due_date,
            overdue_only=inp.overdue,
            upcoming_only=inp.upcoming,
            search=inp.search,
            page=1,
            page_size=inp.limit,
        )
        return {
            "total": page.total,
            "tasks": [
                self._format_task_for_ai(t.model_dump(mode="json")) for t in page.items
            ],
        }

    async def _handle_get_task_by_id(self, inp: GetTaskByIdInput) -> dict[str, Any]:
        task = await self.task_service.get_task(self.user, inp.task_id)
        return {"task": self._format_task_for_ai(task.model_dump(mode="json"))}

    async def _handle_update_task(self, inp: UpdateTaskInput) -> dict[str, Any]:
        updated = await self.task_service.update_task(
            self.user,
            inp.task_id,
            TaskUpdate(
                title=inp.title,
                description=inp.description,
                due_date=inp.due_date,
                due_time=inp.due_time,
                priority=inp.priority,
                status=inp.status,
                recurrence_rule=inp.recurrence_rule,
                reminder_enabled=inp.reminder_enabled,
                reminder_offset_minutes=inp.reminder_offset_minutes,
            ),
        )
        return {"task": self._format_task_for_ai(updated.model_dump(mode="json"))}

    async def _handle_complete_task(self, inp: CompleteTaskInput) -> dict[str, Any]:
        completed = await self.task_service.complete_task(self.user, inp.task_id)
        result: dict[str, Any] = {
            "task": self._format_task_for_ai(completed.task.model_dump(mode="json"))
        }
        if completed.next_occurrence is not None:
            result["next_occurrence"] = self._format_task_for_ai(
                completed.next_occurrence.model_dump(mode="json")
            )
        return result

    async def _handle_delete_task(self, inp: DeleteTaskInput) -> dict[str, Any]:
        await self.task_service.delete_task(self.user, inp.task_id)
        return {"deleted_task_id": str(inp.task_id)}

    async def _handle_reschedule_task(self, inp: RescheduleTaskInput) -> dict[str, Any]:
        updated = await self.task_service.reschedule_task(
            self.user,
            inp.task_id,
            TaskReschedule(
                due_date=inp.due_date,
                due_time=inp.due_time,
                reminder_offset_minutes=inp.reminder_offset_minutes,
            ),
        )
        return {"task": self._format_task_for_ai(updated.model_dump(mode="json"))}

    async def _handle_get_upcoming_tasks(self, inp: GetUpcomingTasksInput) -> dict[str, Any]:
        tasks = await self.task_service.get_upcoming_tasks(
            self.user, days=inp.days, limit=inp.limit
        )
        return {
            "count": len(tasks),
            "tasks": [self._format_task_for_ai(t.model_dump(mode="json")) for t in tasks],
        }

    async def _handle_create_note(self, inp: CreateNoteInput) -> dict[str, Any]:
        created = await self.note_service.create_note(
            self.user.id,
            NoteCreate(
                title=inp.title,
                content=inp.content,
                summary=inp.summary,
                category=inp.category,
                tags=inp.tags,
                is_pinned=inp.is_pinned,
            ),
        )
        return {"note": created.model_dump(mode="json")}

    async def _handle_get_notes(self, inp: GetNotesInput) -> dict[str, Any]:
        page = await self.note_service.list_notes(
            self.user.id,
            category=inp.category,
            tag=inp.tag,
            pinned_only=inp.pinned_only,
            page=1,
            page_size=inp.limit,
        )
        return {
            "total": page.total,
            "notes": [n.model_dump(mode="json") for n in page.items],
        }

    async def _handle_search_notes(self, inp: SearchNotesInput) -> dict[str, Any]:
        notes = await self.note_service.search_notes(
            self.user.id,
            inp.query,
            category=inp.category,
            tag=inp.tag,
            limit=inp.limit,
        )
        return {
            "count": len(notes),
            "notes": [n.model_dump(mode="json") for n in notes],
        }

    async def _handle_update_note(self, inp: UpdateNoteInput) -> dict[str, Any]:
        updated = await self.note_service.update_note(
            self.user.id,
            inp.note_id,
            NoteUpdate(
                title=inp.title,
                content=inp.content,
                summary=inp.summary,
                category=inp.category,
                tags=inp.tags,
                is_pinned=inp.is_pinned,
            ),
        )
        return {"note": updated.model_dump(mode="json")}

    async def _handle_delete_note(self, inp: DeleteNoteInput) -> dict[str, Any]:
        await self.note_service.delete_note(self.user.id, inp.note_id)
        return {"deleted_note_id": str(inp.note_id)}

    async def _handle_get_current_datetime(
        self, inp: GetCurrentDatetimeInput
    ) -> dict[str, Any]:
        tz_name = inp.timezone_override or self.user.timezone or "UTC"
        tz = get_zone(tz_name)
        now_utc = datetime.now(timezone.utc)
        now_local = now_utc.astimezone(tz)
        return {
            "utc_iso": now_utc.isoformat(),
            "local_iso": now_local.isoformat(),
            "local_date": now_local.date().isoformat(),
            "local_time": now_local.strftime("%H:%M:%S"),
            "weekday": now_local.strftime("%A"),
            "timezone": tz_name,
        }

    async def _handle_get_user_preferences(
        self, inp: GetUserPreferencesInput
    ) -> dict[str, Any]:
        return {
            "full_name": self.user.full_name,
            "timezone": self.user.timezone,
            "default_reminder_minutes": self.user.default_reminder_minutes,
            "in_app_notifications_enabled": self.user.in_app_notifications_enabled,
            "push_notifications_enabled": self.user.push_notifications_enabled,
            "email_notifications_enabled": self.user.email_notifications_enabled,
        }
