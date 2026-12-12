from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.note_repository import NoteRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.task_repository import TaskRepository
from app.schemas.assistant import ConversationSummary
from app.schemas.dashboard import DashboardStats, DashboardSummaryResponse
from app.schemas.note import NoteResponse
from app.schemas.notification import NotificationResponse
from app.services.task_service import TaskService
from app.utils.datetime_utils import (
    get_zone,
    greeting_for_timezone,
    local_day_bounds_utc,
)


class DashboardService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.tasks = TaskRepository(session)
        self.task_service = TaskService(session)
        self.notes = NoteRepository(session)
        self.conversations = ConversationRepository(session)
        self.notifications = NotificationRepository(session)

    async def get_summary(self, user: User) -> DashboardSummaryResponse:
        now_utc = datetime.now(timezone.utc)
        tz = get_zone(user.timezone)
        local_today = now_utc.astimezone(tz).date()
        today_start_utc, today_end_utc = local_day_bounds_utc(local_today, user.timezone)

        counts = await self.tasks.get_dashboard_counts(
            user.id,
            today_start_utc=today_start_utc,
            today_end_utc=today_end_utc,
            now_utc=now_utc,
        )
        total_notes = await self.notes.count_for_user(user.id)
        unread_notifications = await self.notifications.unread_count(user.id)

        due_today = await self.tasks.get_due_between(
            user.id, today_start_utc, today_end_utc, active_only=True, limit=10
        )
        overdue = await self.tasks.get_overdue(user.id, now_utc=now_utc, limit=10)
        upcoming = await self.tasks.get_upcoming(user.id, from_dt=now_utc, limit=8)
        recent_notes = await self.notes.list_recent(user.id, limit=5)
        recent_convs_raw = await self.conversations.list_conversations(user.id, limit=5)
        upcoming_reminders = await self.notifications.get_upcoming_reminders(
            user.id, now_utc=now_utc, limit=6
        )

        recent_convs = [
            ConversationSummary(
                id=conv.id,
                title=conv.title,
                last_message_at=conv.last_message_at,
                created_at=conv.created_at,
                message_count=msg_count,
                preview=preview,
            )
            for conv, msg_count, preview in recent_convs_raw
        ]

        return DashboardSummaryResponse(
            greeting=greeting_for_timezone(user.timezone, now_utc),
            today_date=local_today.isoformat(),
            timezone=user.timezone,
            stats=DashboardStats(
                total_pending_tasks=counts["total_pending_tasks"],
                tasks_due_today=counts["tasks_due_today"],
                overdue_tasks=counts["overdue_tasks"],
                completed_tasks=counts["completed_tasks"],
                total_notes=total_notes,
                unread_notifications=unread_notifications,
            ),
            due_today_tasks=[self.task_service._to_response(t, user) for t in due_today],
            overdue_tasks_list=[self.task_service._to_response(t, user) for t in overdue],
            upcoming_tasks=[self.task_service._to_response(t, user) for t in upcoming],
            recent_notes=[NoteResponse.model_validate(n) for n in recent_notes],
            recent_conversations=recent_convs,
            upcoming_reminders=[
                NotificationResponse.model_validate(r) for r in upcoming_reminders
            ],
        )
