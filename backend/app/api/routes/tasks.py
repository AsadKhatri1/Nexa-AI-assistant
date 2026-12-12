from __future__ import annotations

from datetime import date, datetime
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user
from app.db.session import get_db
from app.models.task import TaskPriority, TaskStatus
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.task import (
    PaginatedResponse,
    TaskCompleteResponse,
    TaskCreate,
    TaskReschedule,
    TaskResponse,
    TaskUpdate,
)
from app.services.task_service import TaskService

router = APIRouter(prefix="/tasks", tags=["Tasks"])


@router.get("", response_model=PaginatedResponse[TaskResponse])
async def list_tasks(
    status_filter: Optional[TaskStatus] = Query(default=None, alias="status"),
    priority: Optional[TaskPriority] = Query(default=None),
    due_date: Optional[date] = Query(default=None),
    overdue: bool = Query(default=False),
    upcoming: bool = Query(default=False),
    due_from: Optional[datetime] = Query(default=None),
    due_to: Optional[datetime] = Query(default=None),
    search: Optional[str] = Query(default=None, max_length=200),
    sort_by: str = Query(default="due_at", pattern="^(due_at|priority|created_at|title|status)$"),
    sort_order: str = Query(default="asc", pattern="^(asc|desc)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> PaginatedResponse[TaskResponse]:
    service = TaskService(session)
    return await service.list_tasks(
        current_user,
        status_filter=status_filter.value if status_filter else None,
        priority=priority.value if priority else None,
        due_date_filter=due_date,
        overdue_only=overdue,
        upcoming_only=upcoming,
        due_from=due_from,
        due_to=due_to,
        search=search,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
async def create_task(
    payload: TaskCreate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> TaskResponse:
    service = TaskService(session)
    return await service.create_task(current_user, payload)


@router.get("/{task_id}", response_model=TaskResponse)
async def get_task(
    task_id: UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> TaskResponse:
    service = TaskService(session)
    return await service.get_task(current_user, task_id)


@router.patch("/{task_id}", response_model=TaskResponse)
async def update_task(
    task_id: UUID,
    payload: TaskUpdate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> TaskResponse:
    service = TaskService(session)
    return await service.update_task(current_user, task_id, payload)


@router.post("/{task_id}/reschedule", response_model=TaskResponse)
async def reschedule_task(
    task_id: UUID,
    payload: TaskReschedule,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> TaskResponse:
    service = TaskService(session)
    return await service.reschedule_task(current_user, task_id, payload)


@router.post("/{task_id}/complete", response_model=TaskCompleteResponse)
async def complete_task(
    task_id: UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> TaskCompleteResponse:
    service = TaskService(session)
    return await service.complete_task(current_user, task_id)


@router.delete("/{task_id}", response_model=MessageResponse)
async def delete_task(
    task_id: UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> MessageResponse:
    service = TaskService(session)
    await service.delete_task(current_user, task_id)
    return MessageResponse(message="Task deleted successfully.")
