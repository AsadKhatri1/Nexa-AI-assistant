from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models.notification import Notification, NotificationStatus
from app.repositories.notification_repository import NotificationRepository
from app.repositories.user_repository import UserRepository
from app.schemas.task import TaskCreate
from app.services.notification_service import NotificationService
from app.services.task_service import TaskService
from app.workers.notifications import (
    deliver_notification_job,
    reconcile_due_notifications_job,
)
from tests.conftest import FakeNotificationQueue, register_and_login


@pytest.mark.asyncio
async def test_end_to_end_task_reminder_scheduling_reschedule_and_cancel(
    client: AsyncClient,
    session_factory,
    fake_queue: FakeNotificationQueue,
):
    auth = await register_and_login(
        client, email="flow@example.com", timezone_name="America/New_York"
    )
    tomorrow = (date.today() + timedelta(days=2)).isoformat()

    # 1. Create task -> reminder automatically scheduled 60 min before due time
    create_resp = await client.post(
        "/api/v1/tasks",
        headers=auth["headers"],
        json={
            "title": "Submit assignment",
            "due_date": tomorrow,
            "due_time": "16:00",
            "priority": "high",
        },
    )
    assert create_resp.status_code == 201
    task_data = create_resp.json()
    task_id = task_data["id"]

    assert len(fake_queue.enqueued) == 1
    first_job_id = fake_queue.enqueued[0]["job_id"]
    due_dt = datetime.fromisoformat(task_data["due_at"])
    scheduled_dt = fake_queue.enqueued[0]["defer_until"]
    assert abs((due_dt - scheduled_dt).total_seconds() - 3600) < 2

    # 2. Reschedule task -> previous reminder cancelled, new reminder scheduled
    later_day = (date.today() + timedelta(days=4)).isoformat()
    resched = await client.post(
        f"/api/v1/tasks/{task_id}/reschedule",
        headers=auth["headers"],
        json={"due_date": later_day, "due_time": "18:00"},
    )
    assert resched.status_code == 200
    assert first_job_id in fake_queue.cancelled
    assert len(fake_queue.enqueued) == 2
    second_job_id = fake_queue.enqueued[1]["job_id"]

    # 3. Complete task -> active reminder cancelled
    comp = await client.post(
        f"/api/v1/tasks/{task_id}/complete", headers=auth["headers"]
    )
    assert comp.status_code == 200
    assert second_job_id in fake_queue.cancelled

    # Verify DB notification statuses reflect cancellation
    notif_resp = await client.get("/api/v1/notifications", headers=auth["headers"])
    assert notif_resp.status_code == 200
    statuses = [n["status"] for n in notif_resp.json()["items"]]
    assert statuses.count("cancelled") == 2


@pytest.mark.asyncio
async def test_duplicate_notification_prevention_and_worker_delivery(
    session_factory,
    fake_queue: FakeNotificationQueue,
):
    async with session_factory() as session:
        user = await UserRepository(session).create(
            email="dedup@example.com",
            hashed_password=hash_password("Password123!"),
            full_name="Dedup User",
            timezone_name="UTC",
        )
        await session.commit()

        task_service = TaskService(session, NotificationService(session, queue=fake_queue))
        task = await task_service.create_task(
            user,
            TaskCreate(
                title="Investor call",
                due_date=date.today() + timedelta(days=1),
                due_time="15:00",
            ),
        )
        stmt = select(Notification).where(Notification.task_id == task.id)
        notif = (await session.execute(stmt)).scalar_one()
        notif_id = str(notif.id)

    ctx = {"session_factory": session_factory, "queue": fake_queue}

    # First delivery succeeds
    first_outcome = await deliver_notification_job(ctx, notif_id)
    assert first_outcome == "sent"

    # Second concurrent/duplicate worker invocation is strictly skipped!
    second_outcome = await deliver_notification_job(ctx, notif_id)
    assert second_outcome == "skipped"

    async with session_factory() as verify_session:
        stored = await NotificationRepository(verify_session).get_by_id_internal(notif.id)
        assert stored is not None
        assert stored.status == NotificationStatus.SENT.value
        assert stored.sent_at is not None
        assert len(stored.delivery_attempts) == 1


@pytest.mark.asyncio
async def test_worker_retry_behavior_and_terminal_failure(
    session_factory,
    fake_queue: FakeNotificationQueue,
):
    async with session_factory() as session:
        user = await UserRepository(session).create(
            email="retry@example.com",
            hashed_password=hash_password("Password123!"),
            full_name="Retry User",
            timezone_name="UTC",
        )
        # Disable in-app so push failure triggers retry logic cleanly
        user.in_app_notifications_enabled = False
        user.push_notifications_enabled = True
        await session.commit()

        notif_service = NotificationService(session, queue=fake_queue)
        await notif_service.repo.upsert_push_subscription(
            user_id=user.id,
            endpoint="https://push.example.com/sub/1",
            p256dh_key="p256dh_dummy_key_1234567890",
            auth_key="auth_dummy_12345",
        )
        notif = Notification(
            user_id=user.id,
            type="task_reminder",
            channel="push",
            title="Retry test",
            message="Testing transient push failure",
            scheduled_for=datetime.now(timezone.utc),
            status=NotificationStatus.SCHEDULED.value,
            max_retries=2,
            delivery_attempts=[],
        )
        await notif_service.repo.create(notif)
        await session.commit()
        notif_id = str(notif.id)

    def failing_push(**kwargs):
        raise RuntimeError("503 Push Gateway Unavailable")

    ctx = {
        "session_factory": session_factory,
        "queue": fake_queue,
        "push_sender": failing_push,
    }

    # Attempt 1 -> requeued as scheduled with retry_count=1
    outcome_1 = await deliver_notification_job(ctx, notif_id)
    assert outcome_1 == "scheduled"
    assert len(fake_queue.enqueued) == 1

    # Attempt 2 -> exhausts max_retries=2 -> terminal failed
    outcome_2 = await deliver_notification_job(ctx, notif_id)
    assert outcome_2 == "failed"

    async with session_factory() as verify_session:
        stored = await NotificationRepository(verify_session).get_by_id_internal(notif.id)
        assert stored is not None
        assert stored.status == NotificationStatus.FAILED.value
        assert stored.retry_count == 2
        assert "503 Push Gateway Unavailable" in (stored.last_error or "")
        assert len(stored.delivery_attempts) == 2


@pytest.mark.asyncio
async def test_reconciliation_recovers_due_notifications_after_restart(
    session_factory,
    fake_queue: FakeNotificationQueue,
):
    async with session_factory() as session:
        user = await UserRepository(session).create(
            email="reconcile@example.com",
            hashed_password=hash_password("Password123!"),
            full_name="Reconcile User",
            timezone_name="UTC",
        )
        await session.commit()

        # Simulate a persisted notification whose Redis job was lost during restart
        notif = Notification(
            user_id=user.id,
            type="task_reminder",
            channel="in_app",
            title="Missed reminder",
            message="Recovered by reconciliation job",
            scheduled_for=datetime.now(timezone.utc) - timedelta(minutes=2),
            status=NotificationStatus.SCHEDULED.value,
            delivery_attempts=[],
        )
        session.add(notif)
        await session.commit()
        notif_id = notif.id

    ctx = {"session_factory": session_factory, "queue": fake_queue}
    processed = await reconcile_due_notifications_job(ctx)
    assert processed == 1

    async with session_factory() as verify_session:
        stored = await NotificationRepository(verify_session).get_by_id_internal(notif_id)
        assert stored is not None
        assert stored.status == NotificationStatus.SENT.value


@pytest.mark.asyncio
async def test_push_subscription_lifecycle_and_isolation(client: AsyncClient):
    user_a = await register_and_login(client, email="push_a@example.com")
    user_b = await register_and_login(client, email="push_b@example.com")

    create_resp = await client.post(
        "/api/v1/notifications/push-subscriptions",
        headers=user_a["headers"],
        json={
            "endpoint": "https://fcm.googleapis.com/fcm/send/example-token-12345",
            "keys": {
                "p256dh": "BEl62iUYgUivxIkv69yViEuiBIa-Ib9-SkvMeAtA3LFgDzkrxZJjSgSnfckjBJuBkr3qBUYIHBQFLXYp5Nksh8U",
                "auth": "tBHItJI5svbpez7KI4CCXg",
            },
            "user_agent": "Chrome/130",
        },
    )
    assert create_resp.status_code == 201
    sub_id = create_resp.json()["id"]

    # User B cannot delete User A's push subscription
    other_del = await client.delete(
        f"/api/v1/notifications/push-subscriptions/{sub_id}",
        headers=user_b["headers"],
    )
    assert other_del.status_code == 404

    # User A lists and deletes subscription
    listed = await client.get(
        "/api/v1/notifications/push-subscriptions", headers=user_a["headers"]
    )
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    del_resp = await client.delete(
        f"/api/v1/notifications/push-subscriptions/{sub_id}",
        headers=user_a["headers"],
    )
    assert del_resp.status_code == 200
