"""Database engine/session management.

The engine is created lazily so the API can start (and report a clear health
status) even when PostgreSQL is not configured or not reachable.
"""

import logging
from collections.abc import Iterator
from functools import lru_cache
from typing import Literal

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

logger = logging.getLogger(__name__)

DbStatus = Literal["ok", "unavailable", "not_configured"]


def build_engine(url: str) -> Engine:
    connect_args: dict[str, object] = {}
    if url.startswith("postgresql"):
        connect_args["timeout"] = 3  # pg8000: connect/socket timeout (s)
    return create_engine(url, pool_pre_ping=True, connect_args=connect_args)


@lru_cache
def get_engine() -> Engine | None:
    settings = get_settings()
    if not settings.database_configured:
        return None
    return build_engine(settings.database_url)  # type: ignore[arg-type]


def get_session() -> Iterator[Session]:
    engine = get_engine()
    if engine is None:
        raise RuntimeError("Database is not configured (AURA_DATABASE_URL is empty).")
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as session:
        yield session


def check_database(engine: Engine | None) -> DbStatus:
    """Run a trivial query. Never leaks connection details to callers."""
    if engine is None:
        return "not_configured"
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return "ok"
    except Exception as exc:  # noqa: BLE001 - report as unavailable, log type only
        logger.warning("Database health check failed: %s", type(exc).__name__)
        return "unavailable"
