"""Authentication: resolve the request's Principal on the server side.

Business code depends only on ``CurrentPrincipal``; it never reads a user id
from the request body, query or headers. Today the only mechanism is the
development principal; a JWT verifier will be added here later without
changing any router or service.
"""

import logging
import uuid
from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import DEV_PRINCIPAL_DISPLAY_NAME, DEV_PRINCIPAL_USER_ID, Settings
from app.database.session import get_db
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


def get_current_principal(
    request: Request, session: Annotated[Session, Depends(get_db)]
) -> Principal:
    settings: Settings = request.app.state.settings
    if settings.dev_principal_enabled:
        # Defence in depth: Settings already refuses this combination at startup.
        if settings.env != "development":
            logger.error("Dev principal requested outside development; request refused")
            raise _unauthenticated()
        _ensure_dev_user(request, session)
        return Principal(user_id=DEV_PRINCIPAL_USER_ID, auth_method="dev")
    # No real authentication mechanism yet (JWT pending).
    raise _unauthenticated()


CurrentPrincipal = Annotated[Principal, Depends(get_current_principal)]
