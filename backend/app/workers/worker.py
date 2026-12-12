from __future__ import annotations

import logging
from typing import Any

from arq import cron
from arq.connections import RedisSettings

from app.core.config import get_settings
from app.workers.notifications import (
    deliver_notification_job,
    reconcile_due_notifications_job,
)
from app.workers.queue import notification_queue
from app.workers.tasks import reconcile_missing_task_reminders_job

logger = logging.getLogger(__name__)
settings = get_settings()


async def on_startup(ctx: dict[str, Any]) -> None:
    logger.info("Nexa ARQ worker starting up...")
    await notification_queue.connect()
    ctx["queue"] = notification_queue
    # Immediately reconcile any notifications that became due while worker was offline
    await reconcile_due_notifications_job(ctx)


async def on_shutdown(ctx: dict[str, Any]) -> None:
    logger.info("Nexa ARQ worker shutting down...")
    await notification_queue.close()


class WorkerSettings:
    functions = [
        deliver_notification_job,
        reconcile_due_notifications_job,
        reconcile_missing_task_reminders_job,
    ]
    cron_jobs = [
        # Run every minute to recover any due notifications across restarts
        cron(reconcile_due_notifications_job, second=0),
        # Run every 15 minutes to repair any active task missing a scheduled reminder
        cron(reconcile_missing_task_reminders_job, minute={0, 15, 30, 45}, second=30),
    ]
    on_startup = on_startup
    on_shutdown = on_shutdown
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    max_jobs = 20
    job_timeout = 60
    keep_result = 3600
