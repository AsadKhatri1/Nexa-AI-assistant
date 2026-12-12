from __future__ import annotations

import logging
from datetime import datetime
from typing import Optional
from uuid import UUID

from arq import create_pool
from arq.connections import ArqRedis, RedisSettings
from arq.jobs import Job

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class NotificationQueue:
    """Thin abstraction over ARQ/Redis for scheduling and cancelling delayed notification jobs."""

    def __init__(self) -> None:
        self._pool: Optional[ArqRedis] = None

    async def connect(self) -> Optional[ArqRedis]:
        if self._pool is not None:
            return self._pool
        settings = get_settings()
        try:
            redis_settings = RedisSettings.from_dsn(settings.redis_url)
            self._pool = await create_pool(redis_settings)
            return self._pool
        except Exception as exc:
            logger.warning("Could not connect to Redis/ARQ pool (%s); falling back to DB reconciliation.", exc)
            return None

    async def close(self) -> None:
        if self._pool is not None:
            await self._pool.aclose()
            self._pool = None

    def set_pool(self, pool: Optional[ArqRedis]) -> None:
        """Allow test injection of a mock/fake queue pool."""
        self._pool = pool

    async def enqueue_notification(
        self,
        notification_id: UUID,
        defer_until: datetime,
        job_id: str,
    ) -> Optional[str]:
        pool = self._pool or await self.connect()
        if pool is None:
            return None
        try:
            job = await pool.enqueue_job(
                "deliver_notification_job",
                str(notification_id),
                _job_id=job_id,
                _defer_until=defer_until,
            )
            return job.job_id if job is not None else job_id
        except Exception as exc:
            logger.warning("Failed to enqueue notification %s in ARQ: %s", notification_id, exc)
            return None

    async def cancel_job(self, job_id: Optional[str]) -> bool:
        if not job_id:
            return False
        pool = self._pool or await self.connect()
        if pool is None:
            return False
        try:
            job = Job(job_id=job_id, redis=pool)
            await job.abort(timeout=1.0)
            return True
        except Exception as exc:
            logger.debug("Could not abort ARQ job %s (may already be gone): %s", job_id, exc)
            return False


notification_queue = NotificationQueue()
