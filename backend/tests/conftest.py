from __future__ import annotations

from datetime import datetime
from typing import Any, Optional
from uuid import UUID

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.workers.queue import NotificationQueue, notification_queue


class FakeNotificationQueue(NotificationQueue):
    """In-memory test double recording scheduled and cancelled ARQ jobs."""

    def __init__(self) -> None:
        super().__init__()
        self.enqueued: list[dict[str, Any]] = []
        self.cancelled: list[str] = []

    async def enqueue_notification(
        self,
        notification_id: UUID,
        defer_until: datetime,
        job_id: str,
    ) -> Optional[str]:
        self.enqueued.append(
            {
                "notification_id": notification_id,
                "defer_until": defer_until,
                "job_id": job_id,
            }
        )
        return job_id

    async def cancel_job(self, job_id: Optional[str]) -> bool:
        if job_id:
            self.cancelled.append(job_id)
            return True
        return False


@pytest_asyncio.fixture
async def db_engine():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def session_factory(db_engine):
    return async_sessionmaker(
        bind=db_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
        autocommit=False,
    )


@pytest_asyncio.fixture
async def db_session(session_factory):
    async with session_factory() as session:
        yield session


@pytest.fixture
def fake_queue(monkeypatch) -> FakeNotificationQueue:
    q = FakeNotificationQueue()
    monkeypatch.setattr(notification_queue, "enqueue_notification", q.enqueue_notification)
    monkeypatch.setattr(notification_queue, "cancel_job", q.cancel_job)
    return q


@pytest_asyncio.fixture
async def client(session_factory, fake_queue):
    settings = get_settings()
    settings.rate_limit_enabled = False

    app = create_app()

    async def _override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


async def register_and_login(
    client: AsyncClient,
    *,
    email: str = "alex@nexa.app",
    password: str = "StrongPass123!",
    full_name: str = "Alex Morgan",
    timezone_name: str = "America/New_York",
) -> dict[str, Any]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "full_name": full_name,
            "timezone": timezone_name,
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return {
        "user": data["user"],
        "access_token": data["access_token"],
        "refresh_token": data["refresh_token"],
        "headers": {"Authorization": f"Bearer {data['access_token']}"},
    }
