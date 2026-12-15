"""Authentication: resolve the request's Principal on the server side.

Business code depends only on ``CurrentPrincipal``; it never reads a user id
from the request body, query or headers. Today the only mechanism is the
development principal; a JWT verifier will be added here later without
changing any router or service.

Two steps (P2-01):

* :func:`authenticate_request` decides *who* the caller is from server-side
  configuration only; it needs no database and raises 401 when there is no
  principal.
* :func:`provision_principal` makes sure the principal's ``users`` row exists;
  it needs the database (unavailable -> 503).

``CurrentPrincipal`` runs both and is what every data route uses. Only the
assistant's fixed emergency reply, which reads and writes no data, uses
``AuthenticatedPrincipal`` alone: authentication is still required there.
"""

import logging
import uuid
from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import DEV_PRINCIPAL_DISPLAY_NAME, DEV_PRINCIPAL_USER_ID, Settings
from app.database.session import DatabaseUnavailableError, get_db
from app.models import User

logger = logging.getLogger(__name__)

AuthMethod = Literal["dev"]


@dataclass(frozen=True)
class Principal:
    user_id: uuid.UUID
    auth_method: AuthMethod


def _unauthenticated() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _ensure_dev_user(request: Request, session: Session) -> None:
    """Create the dev user row once (idempotent, race-safe)."""
    if getattr(request.app.state, "dev_user_ready", False):
        return
    if session.get(User, DEV_PRINCIPAL_USER_ID) is None:
        session.add(User(id=DEV_PRINCIPAL_USER_ID, display_name=DEV_PRINCIPAL_DISPLAY_NAME))
        try:
            session.commit()
            logger.info("Created development principal user")
        except IntegrityError:
            session.rollback()  # created concurrently by another request
    request.app.state.dev_user_ready = True


def authenticate_request(request: Request) -> Principal:
    """Resolve the caller from server-side configuration. No database access."""
    settings: Settings = request.app.state.settings
    if settings.dev_principal_enabled:
        # Defence in depth: Settings already refuses this combination at startup.
        if settings.env != "development":
            logger.error("Dev principal requested outside development; request refused")
            raise _unauthenticated()
        return Principal(user_id=DEV_PRINCIPAL_USER_ID, auth_method="dev")
    # No real authentication mechanism yet (JWT pending).
    raise _unauthenticated()


def provision_principal(request: Request, principal: Principal) -> None:
    """Make sure the principal's user row exists (database required).

    For routes that cannot use ``CurrentPrincipal`` as a dependency. Raises
    :class:`DatabaseUnavailableError` or a ``DBAPIError`` (both mapped to 503)
    exactly as ``CurrentPrincipal`` does.
    """
    if principal.auth_method != "dev":  # pragma: no cover - only "dev" exists today
        return
    if getattr(request.app.state, "dev_user_ready", False):
        return
    factory = request.app.state.session_factory
    if factory is None:
        raise DatabaseUnavailableError("database not configured")
    with factory() as session:
        _ensure_dev_user(request, session)


def get_current_principal(
    request: Request, session: Annotated[Session, Depends(get_db)]
) -> Principal:
    principal = authenticate_request(request)
    _ensure_dev_user(request, session)
    return principal


AuthenticatedPrincipal = Annotated[Principal, Depends(authenticate_request)]
"""Authenticated caller WITHOUT the database step. Use only where no user data is
read or written (the assistant's fixed emergency reply, P2-01); call
:func:`provision_principal` before any other work."""

CurrentPrincipal = Annotated[Principal, Depends(get_current_principal)]
