from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from sqlalchemy import and_, asc, desc, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.notification import Notification, NotificationStatus, PushSubscription


class NotificationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, notification: Notification) -> Notification:
        self.session.add(notification)
        await self.session.flush()
        return notification

    async def get_by_id(self, user_id: UUID, notification_id: UUID) -> Optional[Notification]:
        stmt = select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == user_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_id_internal(self, notification_id: UUID) -> Optional[Notification]:
        stmt = select(Notification).where(Notification.id == notification_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_idempotency_key(self, idempotency_key: str) -> Optional[Notification]:
        stmt = select(Notification).where(Notification.idempotency_key == idempotency_key)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_notifications(
        self,
        user_id: UUID,
        *,
        status: Optional[str] = None,
        unread_only: bool = False,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[Notification], int, int]:
        conditions = [Notification.user_id == user_id]
        if status:
            conditions.append(Notification.status == status)
        if unread_only:
            conditions.append(Notification.is_read.is_(False))

        where_clause = and_(*conditions)
        total_stmt = select(func.count(Notification.id)).where(where_clause)
        total = int((await self.session.execute(total_stmt)).scalar_one() or 0)

        unread_stmt = select(func.count(Notification.id)).where(
            Notification.user_id == user_id,
            Notification.is_read.is_(False),
            Notification.status == NotificationStatus.SENT.value,
        )
        unread_count = int((await self.session.execute(unread_stmt)).scalar_one() or 0)

        offset = max(0, (page - 1) * page_size)
        stmt = (
            select(Notification)
            .where(where_clause)
            .order_by(desc(Notification.created_at))
            .offset(offset)
            .limit(page_size)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all()), total, unread_count

    async def get_upcoming_reminders(
        self,
        user_id: UUID,
        *,
        now_utc: datetime,
        limit: int = 5,
    ) -> list[Notification]:
        stmt = (
            select(Notification)
            .where(
                Notification.user_id == user_id,
                Notification.status == NotificationStatus.SCHEDULED.value,
                Notification.scheduled_for.is_not(None),
                Notification.scheduled_for >= now_utc,
            )
            .order_by(asc(Notification.scheduled_for))
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_scheduled_for_task(self, task_id: UUID) -> list[Notification]:
        stmt = select(Notification).where(
            Notification.task_id == task_id,
            Notification.status == NotificationStatus.SCHEDULED.value,
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def find_due_scheduled(
        self, now_utc: datetime, limit: int = 100
    ) -> list[Notification]:
        """Used by background reconciliation to recover scheduled reminders."""
        stmt = (
            select(Notification)
            .where(
                Notification.status == NotificationStatus.SCHEDULED.value,
                Notification.scheduled_for.is_not(None),
                Notification.scheduled_for <= now_utc,
            )
            .order_by(asc(Notification.scheduled_for))
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def mark_as_read(self, notification: Notification) -> Notification:
        if not notification.is_read:
            notification.is_read = True
            notification.read_at = datetime.now(timezone.utc)
            await self.session.flush()
        return notification

    async def mark_all_as_read(self, user_id: UUID) -> int:
        stmt = (
            update(Notification)
            .where(
                Notification.user_id == user_id,
                Notification.is_read.is_(False),
                Notification.status == NotificationStatus.SENT.value,
            )
            .values(is_read=True, read_at=datetime.now(timezone.utc))
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return int(result.rowcount or 0)

    async def unread_count(self, user_id: UUID) -> int:
        stmt = select(func.count(Notification.id)).where(
            Notification.user_id == user_id,
            Notification.is_read.is_(False),
            Notification.status == NotificationStatus.SENT.value,
        )
        return int((await self.session.execute(stmt)).scalar_one() or 0)

    async def claim_for_processing(self, notification_id: UUID) -> bool:
        """Atomic state transition scheduled -> processing to guarantee deduplication."""
        stmt = (
            update(Notification)
            .where(
                Notification.id == notification_id,
                Notification.status == NotificationStatus.SCHEDULED.value,
            )
            .values(
                status=NotificationStatus.PROCESSING.value,
                updated_at=datetime.now(timezone.utc),
            )
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return (result.rowcount or 0) == 1

    # Push subscriptions
    async def upsert_push_subscription(
        self,
        *,
        user_id: UUID,
        endpoint: str,
        p256dh_key: str,
        auth_key: str,
        user_agent: Optional[str] = None,
    ) -> PushSubscription:
        stmt = select(PushSubscription).where(PushSubscription.endpoint == endpoint)
        existing = (await self.session.execute(stmt)).scalar_one_or_none()
        if existing is not None:
            existing.user_id = user_id
            existing.p256dh_key = p256dh_key
            existing.auth_key = auth_key
            existing.user_agent = user_agent
            existing.is_active = True
            await self.session.flush()
            return existing

        sub = PushSubscription(
            user_id=user_id,
            endpoint=endpoint,
            p256dh_key=p256dh_key,
            auth_key=auth_key,
            user_agent=user_agent,
            is_active=True,
        )
        self.session.add(sub)
        await self.session.flush()
        return sub

    async def list_push_subscriptions(
        self, user_id: UUID, *, active_only: bool = True
    ) -> list[PushSubscription]:
        conditions = [PushSubscription.user_id == user_id]
        if active_only:
            conditions.append(PushSubscription.is_active.is_(True))
        stmt = select(PushSubscription).where(and_(*conditions))
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_push_subscription(
        self, user_id: UUID, subscription_id: UUID
    ) -> Optional[PushSubscription]:
        stmt = select(PushSubscription).where(
            PushSubscription.id == subscription_id,
            PushSubscription.user_id == user_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def delete_push_subscription(self, sub: PushSubscription) -> None:
        await self.session.delete(sub)
        await self.session.flush()

    async def count_active_push_subscriptions(self, user_id: UUID) -> int:
        stmt = select(func.count(PushSubscription.id)).where(
            PushSubscription.user_id == user_id,
            PushSubscription.is_active.is_(True),
        )
        return int((await self.session.execute(stmt)).scalar_one() or 0)
