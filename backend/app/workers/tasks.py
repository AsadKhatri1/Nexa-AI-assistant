from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select

from app.db.session import AsyncSessionLocal
from app.models.notification import Notification, NotificationStatus
from app.models.task import Task, TaskStatus
from app.repositories.user_repository import UserRepository
from app.services.notification_service import NotificationService

logger = logging.getLogger(__name__)


async def reconcile_missing_task_reminders_job(ctx: dict[str, Any]) -> int:
    """Ensure active future tasks with reminders enabled have a scheduled notification."""
    session_factory = ctx.get("session_factory") or AsyncSessionLocal
    queue = ctx.get("queue")
    now = datetime.now(timezone.utc)
    repaired = 0

    async with session_factory() as session:
        stmt = select(Task).where(
            Task.status.in_([TaskStatus.PENDING.value, TaskStatus.IN_PROGRESS.value]),
            Task.reminder_enabled.is_(True),
            Task.due_at.is_not(None),
            Task.due_at > now,
        )
        tasks = list((await session.execute(stmt)).scalars().all())
        users_repo = UserRepository(session)
        notif_service = NotificationService(session, queue=queue)

        for task in tasks:
            existing_stmt = select(Notification.id).where(
                Notification.task_id == task.id,
                Notification.status.in_(
                    [
                        NotificationStatus.SCHEDULED.value,
                        NotificationStatus.PROCESSING.value,
                        NotificationStatus.SENT.value,
                    ]
                ),
            )
            existing = (await session.execute(existing_stmt)).first()
            if existing is not None:
                continue

            user = await users_repo.get_by_id(task.user_id)
            if user is None or not user.is_active:
                continue
            await notif_service.schedule_task_reminder(task, user, commit=False)
            repaired += 1

        if repaired > 0:
            await session.commit()
            logger.info("Repaired %d missing task reminders", repaired)
    return repaired
