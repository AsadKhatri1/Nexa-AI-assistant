from __future__ import annotations

import math
from datetime import date, datetime, timezone
from typing import Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.task import Task, TaskStatus
from app.models.user import User
from app.repositories.task_repository import TaskRepository
from app.schemas.task import (
    PaginatedResponse,
    TaskCompleteResponse,
    TaskCreate,
    TaskReschedule,
    TaskResponse,
    TaskUpdate,
)
from app.services.notification_service import NotificationService
from app.utils.datetime_utils import (
    combine_local_to_utc,
    compute_next_recurrence,
    compute_reminder_time,
    ensure_utc,
)


class TaskService:
    def __init__(
        self,
        session: AsyncSession,
        notification_service: Optional[NotificationService] = None,
    ) -> None:
        self.session = session
        self.tasks = TaskRepository(session)
        self.notifications = notification_service or NotificationService(session)

    async def create_task(self, user: User, payload: TaskCreate) -> TaskResponse:
        tz_name = payload.timezone or user.timezone or "UTC"
        due_at = combine_local_to_utc(payload.due_date, payload.due_time, tz_name)
        reminder_offset = (
            payload.reminder_offset_minutes
            if payload.reminder_offset_minutes is not None
            else user.default_reminder_minutes
        )

        task = Task(
            user_id=user.id,
            title=payload.title.strip(),
            description=payload.description.strip() if payload.description else None,
            due_date=payload.due_date,
            due_time=payload.due_time,
            due_at=due_at,
            timezone=tz_name,
            priority=payload.priority.value,
            status=payload.status.value,
            recurrence_rule=payload.recurrence_rule.strip() if payload.recurrence_rule else None,
            reminder_enabled=payload.reminder_enabled,
            reminder_offset_minutes=reminder_offset,
            completed_at=(
                datetime.now(timezone.utc)
                if payload.status == TaskStatus.COMPLETED
                else None
            ),
        )
        await self.tasks.create(task)
        reminder = await self.notifications.schedule_task_reminder(task, user, commit=False)
        await self.session.commit()
        await self.session.refresh(task)
        return self._to_response(task, user, next_reminder_at=reminder.scheduled_for if reminder else None)

    async def get_task(self, user: User, task_id: UUID) -> TaskResponse:
        task = await self.tasks.get_by_id(user.id, task_id)
        if task is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Task not found.",
            )
        return self._to_response(task, user)

    async def list_tasks(
        self,
        user: User,
        *,
        status_filter: Optional[str] = None,
        priority: Optional[str] = None,
        due_date_filter: Optional[date] = None,
        overdue_only: bool = False,
        upcoming_only: bool = False,
        due_from: Optional[datetime] = None,
        due_to: Optional[datetime] = None,
        search: Optional[str] = None,
        sort_by: str = "due_at",
        sort_order: str = "asc",
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[TaskResponse]:
        items, total = await self.tasks.list_tasks(
            user.id,
            status=status_filter,
            priority=priority,
            due_date_filter=due_date_filter,
            overdue_only=overdue_only,
            upcoming_only=upcoming_only,
            due_from=due_from,
            due_to=due_to,
            search=search,
            sort_by=sort_by,
            sort_order=sort_order,
            page=page,
            page_size=page_size,
            user_timezone=user.timezone,
        )
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return PaginatedResponse(
            items=[self._to_response(t, user) for t in items],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    async def get_upcoming_tasks(
        self,
        user: User,
        *,
        days: int = 7,
        limit: int = 20,
    ) -> list[TaskResponse]:
        from datetime import timedelta

        now = datetime.now(timezone.utc)
        to_dt = now + timedelta(days=days) if days > 0 else None
        tasks = await self.tasks.get_upcoming(user.id, from_dt=now, to_dt=to_dt, limit=limit)
        return [self._to_response(t, user) for t in tasks]

    async def update_task(
        self, user: User, task_id: UUID, payload: TaskUpdate
    ) -> TaskResponse:
        task = await self.tasks.get_by_id(user.id, task_id)
        if task is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Task not found.",
            )

        schedule_changed = False
        if payload.title is not None:
            task.title = payload.title.strip()
        if payload.description is not None:
            task.description = payload.description.strip() or None
        if payload.priority is not None:
            task.priority = payload.priority.value
        if payload.recurrence_rule is not None:
            task.recurrence_rule = payload.recurrence_rule.strip() or None

        if payload.timezone is not None:
            task.timezone = payload.timezone
            schedule_changed = True

        if payload.clear_due_date:
            task.due_date = None
            task.due_time = None
            task.due_at = None
            schedule_changed = True
        else:
            if payload.due_date is not None:
                task.due_date = payload.due_date
                schedule_changed = True
            if payload.due_time is not None:
                task.due_time = payload.due_time
                schedule_changed = True
            if schedule_changed:
                task.due_at = combine_local_to_utc(
                    task.due_date, task.due_time, task.timezone or user.timezone
                )

        if payload.reminder_enabled is not None:
            task.reminder_enabled = payload.reminder_enabled
            schedule_changed = True
        if payload.reminder_offset_minutes is not None:
            task.reminder_offset_minutes = payload.reminder_offset_minutes
            schedule_changed = True

        if payload.status is not None:
            prev_status = task.status
            task.status = payload.status.value
            if payload.status == TaskStatus.COMPLETED and prev_status != TaskStatus.COMPLETED.value:
                task.completed_at = datetime.now(timezone.utc)
                schedule_changed = True
            elif payload.status != TaskStatus.COMPLETED:
                task.completed_at = None
                schedule_changed = True

        await self.tasks.save(task)

        reminder = None
        if schedule_changed:
            if task.status in (TaskStatus.COMPLETED.value, TaskStatus.CANCELLED.value):
                await self.notifications.cancel_task_reminders(task.id, commit=False)
            else:
                reminder = await self.notifications.schedule_task_reminder(task, user, commit=False)

        await self.session.commit()
        await self.session.refresh(task)
        return self._to_response(task, user, next_reminder_at=reminder.scheduled_for if reminder else None)

    async def reschedule_task(
        self, user: User, task_id: UUID, payload: TaskReschedule
    ) -> TaskResponse:
        return await self.update_task(
            user,
            task_id,
            TaskUpdate(
                due_date=payload.due_date,
                due_time=payload.due_time,
                timezone=payload.timezone,
                reminder_offset_minutes=payload.reminder_offset_minutes,
            ),
        )

    async def complete_task(self, user: User, task_id: UUID) -> TaskCompleteResponse:
        task = await self.tasks.get_by_id(user.id, task_id)
        if task is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Task not found.",
            )

        task.status = TaskStatus.COMPLETED.value
        task.completed_at = datetime.now(timezone.utc)
        await self.tasks.save(task)
        await self.notifications.cancel_task_reminders(task.id, commit=False)

        # Spawn next occurrence for recurring tasks
        next_task_resp: Optional[TaskResponse] = None
        if task.recurrence_rule and task.due_date is not None:
            next_due_date = compute_next_recurrence(task.due_date, task.recurrence_rule)
            if next_due_date is not None:
                tz_name = task.timezone or user.timezone or "UTC"
                next_due_at = combine_local_to_utc(next_due_date, task.due_time, tz_name)
                next_task = Task(
                    user_id=user.id,
                    title=task.title,
                    description=task.description,
                    due_date=next_due_date,
                    due_time=task.due_time,
                    due_at=next_due_at,
                    timezone=tz_name,
                    priority=task.priority,
                    status=TaskStatus.PENDING.value,
                    recurrence_rule=task.recurrence_rule,
                    reminder_enabled=task.reminder_enabled,
                    reminder_offset_minutes=task.reminder_offset_minutes,
                )
                await self.tasks.create(next_task)
                next_reminder = await self.notifications.schedule_task_reminder(
                    next_task, user, commit=False
                )
                await self.session.flush()
                await self.session.refresh(next_task)
                next_task_resp = self._to_response(
                    next_task,
                    user,
                    next_reminder_at=next_reminder.scheduled_for if next_reminder else None,
                )

        await self.session.commit()
        await self.session.refresh(task)
        return TaskCompleteResponse(
            task=self._to_response(task, user),
            next_occurrence=next_task_resp,
        )

    async def delete_task(self, user: User, task_id: UUID) -> None:
        task = await self.tasks.get_by_id(user.id, task_id)
        if task is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Task not found.",
            )
        await self.notifications.cancel_task_reminders(task.id, commit=False)
        await self.tasks.delete(task)
        await self.session.commit()

    def _to_response(
        self,
        task: Task,
        user: User,
        *,
        next_reminder_at: Optional[datetime] = None,
    ) -> TaskResponse:
        now = datetime.now(timezone.utc)
        is_overdue = bool(
            task.due_at is not None
            and ensure_utc(task.due_at) < now
            and task.status in (TaskStatus.PENDING.value, TaskStatus.IN_PROGRESS.value)
        )
        computed_reminder = next_reminder_at
        if (
            computed_reminder is None
            and task.reminder_enabled
            and task.due_at is not None
            and task.status in (TaskStatus.PENDING.value, TaskStatus.IN_PROGRESS.value)
            and not is_overdue
        ):
            offset = (
                task.reminder_offset_minutes
                if task.reminder_offset_minutes is not None
                else user.default_reminder_minutes
            )
            computed_reminder = compute_reminder_time(ensure_utc(task.due_at), offset)

        data = TaskResponse.model_validate(task)
        if data.due_at is not None:
            data.due_at = ensure_utc(data.due_at)
        data.is_overdue = is_overdue
        data.next_reminder_at = ensure_utc(computed_reminder) if computed_reminder else None
        return data
