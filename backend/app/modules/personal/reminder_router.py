"""Reminders API (in-app only: no SMS / e-mail / push). Requires a principal."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.core.auth import CurrentPrincipal
from app.database.session import get_db
from app.models import ReminderStatus, ReminderType
from app.modules.personal import reminder_service as service
from app.modules.personal.reminder_schemas import (
    ReminderCreate,
    ReminderList,
    ReminderRead,
    ReminderUpdate,
)

router = APIRouter(prefix="/api/reminders", tags=["reminders"])

DbSession = Annotated[Session, Depends(get_db)]

_ERRORS = {
    401: {"description": "Not authenticated"},
    503: {"description": "Database unavailable"},
}
_NOT_FOUND = {404: {"description": "Reminder not found (or not owned by the caller)"}}


@router.post(
    "", response_model=ReminderRead, status_code=status.HTTP_201_CREATED, responses=_ERRORS
)
def create_reminder(
    body: ReminderCreate, principal: CurrentPrincipal, session: DbSession
) -> ReminderRead:
    return service.to_read(service.create_reminder(session, principal, body))


@router.get("", response_model=ReminderList, responses=_ERRORS)
def list_reminders(
    principal: CurrentPrincipal,
    session: DbSession,
    status_filter: Annotated[ReminderStatus | None, Query(alias="status")] = None,
    reminder_type: ReminderType | None = None,
    vehicle_id: uuid.UUID | None = None,
    due: Annotated[
        service.DueFilter | None,
        Query(description="overdue: PENDING and past; upcoming: PENDING within 24 h"),
    ] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> ReminderList:
    now = service.now_utc()  # one clock reading for the filter and the is_overdue flags
    items, total = service.list_reminders(
        session,
        principal,
        status=status_filter,
        reminder_type=reminder_type,
        vehicle_id=vehicle_id,
        due=due,
        limit=limit,
        offset=offset,
        now=now,
    )
    return ReminderList(
        items=[service.to_read(r, now) for r in items], total=total, limit=limit, offset=offset
    )


@router.get("/{reminder_id}", response_model=ReminderRead, responses=_ERRORS | _NOT_FOUND)
def get_reminder(
    reminder_id: uuid.UUID, principal: CurrentPrincipal, session: DbSession
) -> ReminderRead:
    return service.to_read(service.get_reminder(session, principal, reminder_id))


@router.patch("/{reminder_id}", response_model=ReminderRead, responses=_ERRORS | _NOT_FOUND)
def update_reminder(
    reminder_id: uuid.UUID, body: ReminderUpdate, principal: CurrentPrincipal, session: DbSession
) -> ReminderRead:
    return service.to_read(service.update_reminder(session, principal, reminder_id, body))


@router.post(
    "/{reminder_id}/complete",
    response_model=ReminderRead,
    responses=_ERRORS | _NOT_FOUND | {409: {"description": "Reminder is cancelled"}},
)
def complete_reminder(
    reminder_id: uuid.UUID, principal: CurrentPrincipal, session: DbSession
) -> ReminderRead:
    return service.to_read(service.complete_reminder(session, principal, reminder_id))


@router.delete(
    "/{reminder_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_ERRORS | _NOT_FOUND | {400: {"description": "Deletion not confirmed"}},
)
def delete_reminder(
    reminder_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: DbSession,
    confirm: Annotated[bool, Query(description="Must be true: deletion is irreversible.")] = False,
) -> Response:
    if not confirm:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Deletion must be confirmed with confirm=true",
        )
    service.delete_reminder(session, principal, reminder_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
