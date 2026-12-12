from __future__ import annotations

import asyncio
import json
import logging
import math
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Any, Callable, Optional
from uuid import UUID

import aiosmtplib
from fastapi import HTTPException, status
from pywebpush import WebPushException, webpush
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.notification import (
    Notification,
    NotificationChannel,
    NotificationStatus,
)
from app.models.task import Task, TaskStatus
from app.models.user import User
from app.repositories.notification_repository import NotificationRepository
from app.repositories.user_repository import UserRepository
from app.schemas.notification import (
    NotificationListResponse,
    NotificationResponse,
    PushSubscriptionCreate,
    PushSubscriptionResponse,
)
from app.utils.datetime_utils import compute_reminder_time, ensure_utc, utc_to_local
from app.workers.queue import NotificationQueue, notification_queue

logger = logging.getLogger(__name__)


class NotificationService:
    def __init__(
        self,
        session: AsyncSession,
        queue: Optional[NotificationQueue] = None,
        push_sender: Optional[Callable[..., Any]] = None,
        email_sender: Optional[Callable[..., Any]] = None,
    ) -> None:
        self.session = session
        self.repo = NotificationRepository(session)
        self.users = UserRepository(session)
        self.queue = queue or notification_queue
        self.settings = get_settings()
        self._push_sender = push_sender
        self._email_sender = email_sender

    async def schedule_task_reminder(
        self,
        task: Task,
        user: User,
        *,
        commit: bool = False,
    ) -> Optional[Notification]:
        """Cancel obsolete reminders and schedule a single idempotent reminder for a task."""
        await self.cancel_task_reminders(task.id, commit=False)

        if not task.reminder_enabled or task.due_at is None:
            return None
        if task.status not in (TaskStatus.PENDING.value, TaskStatus.IN_PROGRESS.value):
            return None

        due_at_utc = ensure_utc(task.due_at)
        now_utc = datetime.now(timezone.utc)
        # Do not schedule reminders for already overdue tasks
        if due_at_utc <= now_utc:
            return None

        offset_minutes = (
            task.reminder_offset_minutes
            if task.reminder_offset_minutes is not None
            else user.default_reminder_minutes
        )
        scheduled_for = compute_reminder_time(due_at_utc, offset_minutes)
        if scheduled_for < now_utc:
            # Reminder lead time already passed, but task deadline is still in the future: fire promptly
            scheduled_for = now_utc + timedelta(seconds=5)

        idempotency_key = (
            f"task:{task.id}:due:{int(due_at_utc.timestamp())}:offset:{offset_minutes}"
        )
        existing = await self.repo.get_by_idempotency_key(idempotency_key)
        if existing is not None:
            if existing.status == NotificationStatus.CANCELLED.value:
                # Re-use unique key safely by suffixing revision timestamp
                idempotency_key = f"{idempotency_key}:v{int(now_utc.timestamp())}"
            else:
                return existing

        local_due = utc_to_local(due_at_utc, task.timezone or user.timezone)
        due_str = local_due.strftime("%b %d at %I:%M %p %Z").replace(" 0", " ")
        offset_label = self._format_offset_label(offset_minutes)

        notification = Notification(
            user_id=user.id,
            task_id=task.id,
            type="task_reminder",
            channel=self._resolve_channel(user),
            title=f"Upcoming task: {task.title}",
            message=f"'{task.title}' is due {due_str} ({offset_label}).",
            scheduled_for=scheduled_for,
            status=NotificationStatus.SCHEDULED.value,
            idempotency_key=idempotency_key,
            max_retries=3,
            delivery_attempts=[],
        )
        await self.repo.create(notification)

        job_id = f"notif:{notification.id}"
        notification.job_id = job_id
        await self.session.flush()

        await self.queue.enqueue_notification(
            notification_id=notification.id,
            defer_until=scheduled_for,
            job_id=job_id,
        )

        if commit:
            await self.session.commit()
        return notification

    async def cancel_task_reminders(self, task_id: UUID, *, commit: bool = False) -> int:
        pending = await self.repo.get_scheduled_for_task(task_id)
        cancelled_count = 0
        for notif in pending:
            notif.status = NotificationStatus.CANCELLED.value
            if notif.job_id:
                await self.queue.cancel_job(notif.job_id)
            cancelled_count += 1
        await self.session.flush()
        if commit:
            await self.session.commit()
        return cancelled_count

    async def process_notification(self, notification_id: UUID) -> str:
        """Execute delivery for a single notification with deduplication, logging, and retries.

        Returns final status string: 'sent', 'scheduled' (requeued for retry), 'failed', 'skipped'.
        """
        claimed = await self.repo.claim_for_processing(notification_id)
        if not claimed:
            # Already processing, sent, failed, or cancelled -> strict deduplication!
            return "skipped"

        notification = await self.repo.get_by_id_internal(notification_id)
        if notification is None:
            return "skipped"

        # If tied to a task, verify task is still active before sending
        if notification.task_id is not None:
            task = await self.session.get(Task, notification.task_id)
            if task is None or task.status not in (
                TaskStatus.PENDING.value,
                TaskStatus.IN_PROGRESS.value,
            ):
                notification.status = NotificationStatus.CANCELLED.value
                await self.session.commit()
                return "cancelled"

        user = await self.users.get_by_id(notification.user_id)
        if user is None or not user.is_active:
            notification.status = NotificationStatus.CANCELLED.value
            await self.session.commit()
            return "cancelled"

        now = datetime.now(timezone.utc)
        attempts: list[dict[str, Any]] = list(notification.delivery_attempts or [])
        errors: list[str] = []
        any_channel_succeeded = False

        # 1. In-App Channel
        if user.in_app_notifications_enabled:
            any_channel_succeeded = True
            attempts.append(
                {
                    "timestamp": now.isoformat(),
                    "channel": "in_app",
                    "status": "sent",
                    "detail": "Delivered to in-app notification center",
                }
            )

        # 2. Browser Push Channel (VAPID)
        if user.push_notifications_enabled:
            subs = await self.repo.list_push_subscriptions(user.id, active_only=True)
            if subs:
                for sub in subs:
                    try:
                        await self._send_web_push(
                            sub_info={
                                "endpoint": sub.endpoint,
                                "keys": {"p256dh": sub.p256dh_key, "auth": sub.auth_key},
                            },
                            title=notification.title,
                            body=notification.message,
                            task_id=str(notification.task_id) if notification.task_id else None,
                        )
                        sub.last_used_at = now
                        any_channel_succeeded = True
                        attempts.append(
                            {
                                "timestamp": now.isoformat(),
                                "channel": "push",
                                "status": "sent",
                                "subscription_id": str(sub.id),
                            }
                        )
                    except WebPushException as exc:
                        status_code = getattr(getattr(exc, "response", None), "status_code", None)
                        if status_code in (404, 410):
                            sub.is_active = False
                            attempts.append(
                                {
                                    "timestamp": now.isoformat(),
                                    "channel": "push",
                                    "status": "subscription_expired",
                                    "subscription_id": str(sub.id),
                                    "detail": str(exc),
                                }
                            )
                        else:
                            errors.append(f"push:{exc}")
                            attempts.append(
                                {
                                    "timestamp": now.isoformat(),
                                    "channel": "push",
                                    "status": "error",
                                    "subscription_id": str(sub.id),
                                    "detail": str(exc),
                                }
                            )
                    except Exception as exc:
                        errors.append(f"push:{exc}")
                        attempts.append(
                            {
                                "timestamp": now.isoformat(),
                                "channel": "push",
                                "status": "error",
                                "subscription_id": str(sub.id),
                                "detail": str(exc),
                            }
                        )

        # 3. Email Channel (Optional secondary)
        if user.email_notifications_enabled and (
            self.settings.smtp_configured or self._email_sender is not None
        ):
            try:
                await self._send_email(
                    to_email=user.email,
                    subject=notification.title,
                    body=notification.message,
                )
                any_channel_succeeded = True
                attempts.append(
                    {
                        "timestamp": now.isoformat(),
                        "channel": "email",
                        "status": "sent",
                        "detail": f"Email sent to {user.email}",
                    }
                )
            except Exception as exc:
                errors.append(f"email:{exc}")
                attempts.append(
                    {
                        "timestamp": now.isoformat(),
                        "channel": "email",
                        "status": "error",
                        "detail": str(exc),
                    }
                )

        notification.delivery_attempts = attempts

        # Decide final status / retry
        # If there were transient errors AND no external channel succeeded (or in-app disabled), retry
        if errors and (not any_channel_succeeded or not user.in_app_notifications_enabled):
            notification.retry_count += 1
            notification.last_error = "; ".join(errors)[:1000]
            if notification.retry_count < notification.max_retries:
                backoff_seconds = 30 * (2 ** (notification.retry_count - 1))
                retry_at = now + timedelta(seconds=backoff_seconds)
                notification.status = NotificationStatus.SCHEDULED.value
                notification.scheduled_for = retry_at
                retry_job_id = f"notif:{notification.id}:retry:{notification.retry_count}"
                notification.job_id = retry_job_id
                await self.session.commit()
                await self.queue.enqueue_notification(
                    notification_id=notification.id,
                    defer_until=retry_at,
                    job_id=retry_job_id,
                )
                return "scheduled"
            else:
                notification.status = NotificationStatus.FAILED.value
                await self.session.commit()
                return "failed"

        if errors:
            # In-app succeeded, secondary channel failed — still record warning
            notification.last_error = "; ".join(errors)[:1000]

        notification.status = NotificationStatus.SENT.value
        notification.sent_at = now
        await self.session.commit()
        return "sent"

    async def reconcile_due_notifications(self) -> int:
        """Scan persisted scheduled notifications that are due and process them.

        Guarantees recovery after Redis or worker restarts without losing reminders.
        """
        now = datetime.now(timezone.utc)
        due = await self.repo.find_due_scheduled(now, limit=100)
        processed = 0
        for notif in due:
            outcome = await self.process_notification(notif.id)
            if outcome in ("sent", "failed", "scheduled"):
                processed += 1
        return processed

    async def list_notifications(
        self,
        user_id: UUID,
        *,
        status_filter: Optional[str] = None,
        unread_only: bool = False,
        page: int = 1,
        page_size: int = 25,
    ) -> NotificationListResponse:
        items, total, unread_count = await self.repo.list_notifications(
            user_id,
            status=status_filter,
            unread_only=unread_only,
            page=page,
            page_size=page_size,
        )
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return NotificationListResponse(
            items=[NotificationResponse.model_validate(n) for n in items],
            total=total,
            unread_count=unread_count,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    async def mark_read(self, user_id: UUID, notification_id: UUID) -> NotificationResponse:
        notif = await self.repo.get_by_id(user_id, notification_id)
        if notif is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Notification not found.",
            )
        await self.repo.mark_as_read(notif)
        await self.session.commit()
        await self.session.refresh(notif)
        return NotificationResponse.model_validate(notif)

    async def mark_all_read(self, user_id: UUID) -> int:
        updated = await self.repo.mark_all_as_read(user_id)
        await self.session.commit()
        return updated

    async def register_push_subscription(
        self, user_id: UUID, payload: PushSubscriptionCreate
    ) -> PushSubscriptionResponse:
        sub = await self.repo.upsert_push_subscription(
            user_id=user_id,
            endpoint=payload.endpoint,
            p256dh_key=payload.keys.p256dh,
            auth_key=payload.keys.auth,
            user_agent=payload.user_agent,
        )
        user = await self.users.get_by_id(user_id)
        if user is not None and not user.push_notifications_enabled:
            user.push_notifications_enabled = True
        await self.session.commit()
        await self.session.refresh(sub)
        return PushSubscriptionResponse.model_validate(sub)

    async def list_push_subscriptions(self, user_id: UUID) -> list[PushSubscriptionResponse]:
        subs = await self.repo.list_push_subscriptions(user_id, active_only=False)
        return [PushSubscriptionResponse.model_validate(s) for s in subs]

    async def delete_push_subscription(self, user_id: UUID, subscription_id: UUID) -> None:
        sub = await self.repo.get_push_subscription(user_id, subscription_id)
        if sub is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Push subscription not found.",
            )
        await self.repo.delete_push_subscription(sub)
        await self.session.commit()

    async def _send_web_push(
        self,
        *,
        sub_info: dict[str, Any],
        title: str,
        body: str,
        task_id: Optional[str] = None,
    ) -> None:
        payload = json.dumps(
            {
                "title": title,
                "body": body,
                "url": "/tasks" if task_id else "/notifications",
                "task_id": task_id,
            }
        )
        if self._push_sender is not None:
            result = self._push_sender(sub_info=sub_info, payload=payload)
            if asyncio.iscoroutine(result):
                await result
            return

        if not self.settings.vapid_configured:
            raise RuntimeError("VAPID keys are not configured on the server.")

        await asyncio.to_thread(
            webpush,
            subscription_info=sub_info,
            data=payload,
            vapid_private_key=self.settings.vapid_private_key,
            vapid_claims={"sub": self.settings.vapid_claims_email},
        )

    async def _send_email(self, *, to_email: str, subject: str, body: str) -> None:
        if self._email_sender is not None:
            result = self._email_sender(to_email=to_email, subject=subject, body=body)
            if asyncio.iscoroutine(result):
                await result
            return

        msg = EmailMessage()
        msg["From"] = self.settings.smtp_from_email
        msg["To"] = to_email
        msg["Subject"] = f"[Nexa] {subject}"
        msg.set_content(body)

        await aiosmtplib.send(
            msg,
            hostname=self.settings.smtp_host,
            port=self.settings.smtp_port,
            username=self.settings.smtp_username or None,
            password=self.settings.smtp_password or None,
            start_tls=self.settings.smtp_use_tls,
        )

    @staticmethod
    def _resolve_channel(user: User) -> str:
        enabled = []
        if user.in_app_notifications_enabled:
            enabled.append("in_app")
        if user.push_notifications_enabled:
            enabled.append("push")
        if user.email_notifications_enabled:
            enabled.append("email")
        if len(enabled) > 1:
            return NotificationChannel.MULTI.value
        return enabled[0] if enabled else NotificationChannel.IN_APP.value

    @staticmethod
    def _format_offset_label(offset_minutes: int) -> str:
        if offset_minutes == 0:
            return "due now"
        if offset_minutes == 60:
            return "1 hour reminder"
        if offset_minutes % 60 == 0:
            hours = offset_minutes // 60
            return f"{hours} hours before deadline"
        return f"{offset_minutes} minutes before deadline"
