from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Optional
from uuid import UUID

from sqlalchemy import and_, asc, case, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.task import Task, TaskStatus
from app.utils.datetime_utils import local_day_bounds_utc


class TaskRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, task: Task) -> Task:
        self.session.add(task)
        await self.session.flush()
        return task

    async def get_by_id(self, user_id: UUID, task_id: UUID) -> Optional[Task]:
        stmt = select(Task).where(Task.id == task_id, Task.user_id == user_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def save(self, task: Task) -> Task:
        self.session.add(task)
        await self.session.flush()
        return task

    async def delete(self, task: Task) -> None:
        await self.session.delete(task)
        await self.session.flush()

    async def list_tasks(
        self,
        user_id: UUID,
        *,
        status: Optional[str] = None,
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
        user_timezone: str = "UTC",
    ) -> tuple[list[Task], int]:
        now_utc = datetime.now(timezone.utc)
        conditions = [Task.user_id == user_id]

        if status:
            conditions.append(Task.status == status)
        if priority:
            conditions.append(Task.priority == priority)
        if due_date_filter is not None:
            day_start, day_end = local_day_bounds_utc(due_date_filter, user_timezone)
            conditions.append(
                or_(
                    Task.due_date == due_date_filter,
                    and_(Task.due_at >= day_start, Task.due_at < day_end),
                )
            )
        if overdue_only:
            conditions.append(
                and_(
                    Task.due_at.is_not(None),
                    Task.due_at < now_utc,
                    Task.status.in_([TaskStatus.PENDING.value, TaskStatus.IN_PROGRESS.value]),
                )
            )
        if upcoming_only:
            conditions.append(
                and_(
                    Task.due_at.is_not(None),
                    Task.due_at >= now_utc,
                    Task.status.in_([TaskStatus.PENDING.value, TaskStatus.IN_PROGRESS.value]),
                )
            )
        if due_from is not None:
            conditions.append(Task.due_at >= due_from)
        if due_to is not None:
            conditions.append(Task.due_at <= due_to)
        if search:
            pattern = f"%{search.strip()}%"
            conditions.append(
                or_(
                    Task.title.ilike(pattern),
                    Task.description.ilike(pattern),
                )
            )

        where_clause = and_(*conditions)
        count_stmt = select(func.count(Task.id)).where(where_clause)
        total = int((await self.session.execute(count_stmt)).scalar_one() or 0)

        # Sorting
        priority_rank = case(
            (Task.priority == "urgent", 4),
            (Task.priority == "high", 3),
            (Task.priority == "medium", 2),
            (Task.priority == "low", 1),
            else_=0,
        )
        direction = desc if sort_order.lower() == "desc" else asc
        if sort_by == "priority":
            order_cols = [direction(priority_rank), asc(Task.due_at)]
        elif sort_by == "created_at":
            order_cols = [direction(Task.created_at)]
        elif sort_by == "title":
            order_cols = [direction(Task.title)]
        elif sort_by == "status":
            order_cols = [direction(Task.status), asc(Task.due_at)]
        else:
            # Put tasks with due_at first, null due_at last
            null_flag = case((Task.due_at.is_(None), 1), else_=0)
            order_cols = [asc(null_flag), direction(Task.due_at), desc(Task.created_at)]

        offset = max(0, (page - 1) * page_size)
        stmt = (
            select(Task)
            .where(where_clause)
            .order_by(*order_cols)
            .offset(offset)
            .limit(page_size)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all()), total

    async def get_upcoming(
        self,
        user_id: UUID,
        *,
        from_dt: datetime,
        to_dt: Optional[datetime] = None,
        limit: int = 10,
    ) -> list[Task]:
        conditions = [
            Task.user_id == user_id,
            Task.status.in_([TaskStatus.PENDING.value, TaskStatus.IN_PROGRESS.value]),
            Task.due_at.is_not(None),
            Task.due_at >= from_dt,
        ]
        if to_dt is not None:
            conditions.append(Task.due_at <= to_dt)
        stmt = (
            select(Task)
            .where(and_(*conditions))
            .order_by(asc(Task.due_at))
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_overdue(self, user_id: UUID, *, now_utc: datetime, limit: int = 10) -> list[Task]:
        stmt = (
            select(Task)
            .where(
                Task.user_id == user_id,
                Task.status.in_([TaskStatus.PENDING.value, TaskStatus.IN_PROGRESS.value]),
                Task.due_at.is_not(None),
                Task.due_at < now_utc,
            )
            .order_by(asc(Task.due_at))
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_due_between(
        self,
        user_id: UUID,
        start_utc: datetime,
        end_utc: datetime,
        *,
        active_only: bool = True,
        limit: int = 20,
    ) -> list[Task]:
        conditions = [
            Task.user_id == user_id,
            Task.due_at.is_not(None),
            Task.due_at >= start_utc,
            Task.due_at < end_utc,
        ]
        if active_only:
            conditions.append(
                Task.status.in_([TaskStatus.PENDING.value, TaskStatus.IN_PROGRESS.value])
            )
        stmt = select(Task).where(and_(*conditions)).order_by(asc(Task.due_at)).limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def find_potential_duplicate(
        self,
        user_id: UUID,
        title: str,
        due_at: Optional[datetime] = None,
    ) -> Optional[Task]:
        conditions = [
            Task.user_id == user_id,
            func.lower(Task.title) == title.strip().lower(),
            Task.status.in_([TaskStatus.PENDING.value, TaskStatus.IN_PROGRESS.value]),
        ]
        if due_at is not None:
            conditions.append(Task.due_at == due_at)
        stmt = select(Task).where(and_(*conditions)).limit(1)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_dashboard_counts(
        self,
        user_id: UUID,
        *,
        today_start_utc: datetime,
        today_end_utc: datetime,
        now_utc: datetime,
    ) -> dict[str, int]:
        pending_stmt = select(func.count(Task.id)).where(
            Task.user_id == user_id,
            Task.status.in_([TaskStatus.PENDING.value, TaskStatus.IN_PROGRESS.value]),
        )
        due_today_stmt = select(func.count(Task.id)).where(
            Task.user_id == user_id,
            Task.status.in_([TaskStatus.PENDING.value, TaskStatus.IN_PROGRESS.value]),
            Task.due_at.is_not(None),
            Task.due_at >= today_start_utc,
            Task.due_at < today_end_utc,
        )
        overdue_stmt = select(func.count(Task.id)).where(
            Task.user_id == user_id,
            Task.status.in_([TaskStatus.PENDING.value, TaskStatus.IN_PROGRESS.value]),
            Task.due_at.is_not(None),
            Task.due_at < now_utc,
        )
        completed_stmt = select(func.count(Task.id)).where(
            Task.user_id == user_id,
            Task.status == TaskStatus.COMPLETED.value,
        )
        return {
            "total_pending_tasks": int((await self.session.execute(pending_stmt)).scalar_one() or 0),
            "tasks_due_today": int((await self.session.execute(due_today_stmt)).scalar_one() or 0),
            "overdue_tasks": int((await self.session.execute(overdue_stmt)).scalar_one() or 0),
            "completed_tasks": int((await self.session.execute(completed_stmt)).scalar_one() or 0),
        }
