from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis

from app.api.routes import (
    assistant,
    auth,
    dashboard,
    notes,
    notifications,
    settings as settings_routes,
    tasks,
)
from app.core.config import get_settings
from app.core.rate_limit import rate_limiter
from app.workers.queue import notification_queue

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    redis_client: Redis | None = None
    try:
        redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
        await redis_client.ping()
        rate_limiter.set_redis(redis_client)
        await notification_queue.connect()
        logger.info("Connected to Redis for rate limiting and background jobs.")
    except Exception as exc:
        logger.warning("Redis unavailable at startup (%s); running with graceful fallbacks.", exc)

    yield

    await notification_queue.close()
    if redis_client is not None:
        await redis_client.aclose()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description="Nexa — AI Personal Productivity Assistant API",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    api_v1 = APIRouter(prefix=settings.api_v1_prefix)
    api_v1.include_router(auth.router)
    api_v1.include_router(assistant.router)
    api_v1.include_router(tasks.router)
    api_v1.include_router(notes.router)
    api_v1.include_router(notifications.router)
    api_v1.include_router(dashboard.router)
    api_v1.include_router(settings_routes.router)
    app.include_router(api_v1)

    @app.get("/health", tags=["Health"])
    async def health_check() -> dict[str, str]:
        return {"status": "ok", "service": settings.app_name}

    return app


app = create_app()
