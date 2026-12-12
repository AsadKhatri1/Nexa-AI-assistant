from __future__ import annotations

import logging
from typing import Any
from uuid import UUID

from app.db.session import AsyncSessionLocal
from app.services.notification_service import NotificationService

logger = logging.getLogger(__name__)


async def deliver_notification_job(ctx: dict[str, Any], notification_id: str) -> str:
    """ARQ background job that delivers a single scheduled notification."""
    session_factory = ctx.get("session_factory") or AsyncSessionLocal
    queue = ctx.get("queue")
    push_sender = ctx.get("push_sender")
    email_sender = ctx.get("email_sender")

    async with session_factory() as session:
        service = NotificationService(
            session,
            queue=queue,
            push_sender=push_sender,
            email_sender=email_sender,
        )
        outcome = await service.process_notification(UUID(notification_id))
        logger.info("Notification %s processed with outcome=%s", notification_id, outcome)
        return outcome


async def reconcile_due_notifications_job(ctx: dict[str, Any]) -> int:
    """Periodic ARQ cron job ensuring due notifications survive Redis/worker restarts."""
    session_factory = ctx.get("session_factory") or AsyncSessionLocal
    queue = ctx.get("queue")
    push_sender = ctx.get("push_sender")
    email_sender = ctx.get("email_sender")

    async with session_factory() as session:
        service = NotificationService(
            session,
            queue=queue,
            push_sender=push_sender,
            email_sender=email_sender,
        )
        count = await service.reconcile_due_notifications()
        if count > 0:
            logger.info("Reconciled %d due notifications", count)
        return count
