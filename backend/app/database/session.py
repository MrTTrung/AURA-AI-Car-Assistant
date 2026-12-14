"""Database engine/session management.

Each FastAPI app owns its engine (``app.state.engine``), created in
``create_app``. Creating an engine does not connect, so the API still starts
(and reports a clear health status) when PostgreSQL is unreachable.
"""

import logging
from collections.abc import Iterator
from typing import Literal

from fastapi import Request
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

logger = logging.getLogger(__name__)

DbStatus = Literal["ok", "unavailable", "not_configured"]


class DatabaseUnavailableError(RuntimeError):
    """The database is not configured for this app instance."""


def build_engine(url: str) -> Engine:
    connect_args: dict[str, object] = {}
    if url.startswith("postgresql"):
        connect_args["timeout"] = 3  # pg8000: connect/socket timeout (s)
    return create_engine(url, pool_pre_ping=True, connect_args=connect_args)


def make_session_factory(engine: Engine | None) -> sessionmaker[Session] | None:
    if engine is None:
        return None
    return sessionmaker(bind=engine, expire_on_commit=False)


def get_db(request: Request) -> Iterator[Session]:
    """FastAPI dependency: one session per request, rolled back on error."""
    factory: sessionmaker[Session] | None = request.app.state.session_factory
    if factory is None:
        raise DatabaseUnavailableError("database not configured")
    with factory() as session:
        try:
            yield session
        except Exception:
            session.rollback()
            raise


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
