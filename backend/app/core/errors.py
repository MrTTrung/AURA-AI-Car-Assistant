"""Application-wide exception handlers.

Responses never include stack traces, SQL, connection strings or internal ids;
clients get a short message plus the correlation id for support.
"""

import logging

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.core.correlation import get_correlation_id
from app.database.session import DatabaseUnavailableError

logger = logging.getLogger(__name__)


class NotFoundError(Exception):
    """Resource missing or not owned by the principal (indistinguishable on purpose)."""


class DomainValidationError(Exception):
    """Business-rule violation on otherwise well-formed input."""


class ConflictError(Exception):
    """Request conflicts with the current state (e.g. actions still in progress)."""


class ActionNotCompletedError(Exception):
    """A recorded vehicle action ended REJECTED or FAILED. ``payload`` is the
    already-serialized action record (sanitized) returned to the client."""

    def __init__(self, status_code: int, detail: str, payload: dict[str, object]) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail
        self.payload = payload


def _error(status_code: int, detail: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"detail": detail, "correlation_id": get_correlation_id()},
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(NotFoundError)
    async def _not_found(_: Request, exc: NotFoundError) -> JSONResponse:
        return _error(status.HTTP_404_NOT_FOUND, str(exc) or "Not found")

    @app.exception_handler(DomainValidationError)
    async def _domain(_: Request, exc: DomainValidationError) -> JSONResponse:
        return _error(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc))

    @app.exception_handler(ConflictError)
    async def _conflict(_: Request, exc: ConflictError) -> JSONResponse:
        return _error(status.HTTP_409_CONFLICT, str(exc))

    @app.exception_handler(ActionNotCompletedError)
    async def _action(_: Request, exc: ActionNotCompletedError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "detail": exc.detail,
                "correlation_id": get_correlation_id(),
                "action": exc.payload,
            },
        )

    @app.exception_handler(DatabaseUnavailableError)
    async def _db_not_configured(_: Request, __: DatabaseUnavailableError) -> JSONResponse:
        return _error(status.HTTP_503_SERVICE_UNAVAILABLE, "Database unavailable")

    @app.exception_handler(IntegrityError)
    async def _integrity(_: Request, exc: IntegrityError) -> JSONResponse:
        logger.warning("Integrity error: %s", type(exc.orig).__name__)
        return _error(status.HTTP_409_CONFLICT, "Request conflicts with existing data")

    @app.exception_handler(DBAPIError)
    async def _db_error(_: Request, exc: DBAPIError) -> JSONResponse:
        logger.error("Database error: %s", type(exc.orig).__name__)
        return _error(status.HTTP_503_SERVICE_UNAVAILABLE, "Database unavailable")

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error: %s", type(exc).__name__)
        return _error(status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal server error")
