"""Liveness/readiness probe for the API, MySQL and Redis."""

import logging

import redis
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


def probe_database() -> str:
    """Run ``SELECT 1`` against MySQL; return ``ok`` or ``error``."""
    connect_args: dict[str, int] = {}
    if settings.DATABASE_URL.startswith("mysql"):
        connect_args["connect_timeout"] = 2

    engine = None
    try:
        engine = create_engine(
            settings.DATABASE_URL,
            pool_pre_ping=True,
            connect_args=connect_args,
        )
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return "ok"
    except SQLAlchemyError as exc:
        logger.warning("Database health probe failed: %s", exc.__class__.__name__)
        return "error"
    finally:
        if engine is not None:
            engine.dispose()


def probe_redis() -> str:
    """Run ``PING`` against Redis; return ``ok`` or ``error``."""
    client = None
    try:
        client = redis.Redis.from_url(
            settings.REDIS_URL,
            socket_connect_timeout=2,
            socket_timeout=2,
        )
        client.ping()
        return "ok"
    except (redis.RedisError, OSError, ValueError) as exc:
        logger.warning("Redis health probe failed: %s", exc.__class__.__name__)
        return "error"
    finally:
        if client is not None:
            client.close()


@router.get("/health", summary="Service health check")
def health(
    db_status: str = Depends(probe_database),
    redis_status: str = Depends(probe_redis),
) -> JSONResponse:
    """Return dependency status; non-ok dependencies produce HTTP 503."""
    overall = "ok" if db_status == "ok" and redis_status == "ok" else "degraded"
    payload = {"status": overall, "db": db_status, "redis": redis_status}
    return JSONResponse(status_code=200 if overall == "ok" else 503, content=payload)