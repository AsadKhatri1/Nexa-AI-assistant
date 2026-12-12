from __future__ import annotations

from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.dependencies import get_current_user
from app.db.session import get_db
from app.models.notification import NotificationStatus
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.notification import (
    NotificationListResponse,
    NotificationResponse,
    PushSubscriptionCreate,
    PushSubscriptionResponse,
    VapidPublicKeyResponse,
)
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("", response_model=NotificationListResponse)
async def list_notifications(
    status_filter: Optional[NotificationStatus] = Query(default=None, alias="status"),
    unread_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> NotificationListResponse:
    service = NotificationService(session)
    return await service.list_notifications(
        current_user.id,
        status_filter=status_filter.value if status_filter else None,
        unread_only=unread_only,
        page=page,
        page_size=page_size,
    )


@router.patch("/{notification_id}/read", response_model=NotificationResponse)
async def mark_notification_read(
    notification_id: UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> NotificationResponse:
    service = NotificationService(session)
    return await service.mark_read(current_user.id, notification_id)


@router.post("/read-all", response_model=MessageResponse)
async def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> MessageResponse:
    service = NotificationService(session)
    count = await service.mark_all_read(current_user.id)
    return MessageResponse(message=f"Marked {count} notifications as read.")


@router.get("/vapid-public-key", response_model=VapidPublicKeyResponse)
async def get_vapid_public_key(
    current_user: User = Depends(get_current_user),
) -> VapidPublicKeyResponse:
    _ = current_user
    settings = get_settings()
    return VapidPublicKeyResponse(
        public_key=settings.vapid_public_key or None,
        configured=settings.vapid_configured,
    )


@router.get("/push-subscriptions", response_model=list[PushSubscriptionResponse])
async def list_push_subscriptions(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[PushSubscriptionResponse]:
    service = NotificationService(session)
    return await service.list_push_subscriptions(current_user.id)


@router.post(
    "/push-subscriptions",
    response_model=PushSubscriptionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_push_subscription(
    payload: PushSubscriptionCreate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> PushSubscriptionResponse:
    service = NotificationService(session)
    return await service.register_push_subscription(current_user.id, payload)


@router.delete("/push-subscriptions/{subscription_id}", response_model=MessageResponse)
async def delete_push_subscription(
    subscription_id: UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> MessageResponse:
    service = NotificationService(session)
    await service.delete_push_subscription(current_user.id, subscription_id)
    return MessageResponse(message="Push subscription removed.")
