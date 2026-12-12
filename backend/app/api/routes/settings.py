from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.dependencies import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.repositories.notification_repository import NotificationRepository
from app.repositories.user_repository import UserRepository
from app.schemas.dashboard import UserSettingsResponse, UserSettingsUpdate

router = APIRouter(prefix="/settings", tags=["Settings"])


@router.get("", response_model=UserSettingsResponse)
async def get_user_settings(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> UserSettingsResponse:
    settings = get_settings()
    notif_repo = NotificationRepository(session)
    sub_count = await notif_repo.count_active_push_subscriptions(current_user.id)
    return UserSettingsResponse(
        full_name=current_user.full_name,
        email=current_user.email,
        avatar_url=current_user.avatar_url,
        timezone=current_user.timezone,
        default_reminder_minutes=current_user.default_reminder_minutes,
        in_app_notifications_enabled=current_user.in_app_notifications_enabled,
        push_notifications_enabled=current_user.push_notifications_enabled,
        email_notifications_enabled=current_user.email_notifications_enabled,
        vapid_configured=settings.vapid_configured,
        smtp_configured=settings.smtp_configured,
        push_subscriptions_count=sub_count,
    )


@router.patch("", response_model=UserSettingsResponse)
async def update_user_settings(
    payload: UserSettingsUpdate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> UserSettingsResponse:
    repo = UserRepository(session)
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if payload.avatar_url is not None:
        current_user.avatar_url = payload.avatar_url.strip() or None
    if payload.timezone is not None:
        current_user.timezone = payload.timezone
    if payload.default_reminder_minutes is not None:
        current_user.default_reminder_minutes = payload.default_reminder_minutes
    if payload.in_app_notifications_enabled is not None:
        current_user.in_app_notifications_enabled = payload.in_app_notifications_enabled
    if payload.push_notifications_enabled is not None:
        current_user.push_notifications_enabled = payload.push_notifications_enabled
    if payload.email_notifications_enabled is not None:
        current_user.email_notifications_enabled = payload.email_notifications_enabled

    await repo.save(current_user)
    await session.commit()
    await session.refresh(current_user)

    settings = get_settings()
    notif_repo = NotificationRepository(session)
    sub_count = await notif_repo.count_active_push_subscriptions(current_user.id)
    return UserSettingsResponse(
        full_name=current_user.full_name,
        email=current_user.email,
        avatar_url=current_user.avatar_url,
        timezone=current_user.timezone,
        default_reminder_minutes=current_user.default_reminder_minutes,
        in_app_notifications_enabled=current_user.in_app_notifications_enabled,
        push_notifications_enabled=current_user.push_notifications_enabled,
        email_notifications_enabled=current_user.email_notifications_enabled,
        vapid_configured=settings.vapid_configured,
        smtp_configured=settings.smtp_configured,
        push_subscriptions_count=sub_count,
    )
