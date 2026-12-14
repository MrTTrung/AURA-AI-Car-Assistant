"""Reminder use cases. Every query is scoped to the principal's user id."""

import logging
import uuid
from datetime import UTC, datetime, timedelta
from enum import StrEnum

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.auth import Principal
from app.core.errors import ConflictError, DomainValidationError, NotFoundError
from app.models import Reminder, ReminderStatus, ReminderType
from app.modules.personal.reminder_schemas import ReminderCreate, ReminderRead, ReminderUpdate
from app.modules.vehicle import repository as vehicle_repository

logger = logging.getLogger(__name__)

# A reminder set "now" from a slow client is still accepted.
PAST_TOLERANCE = timedelta(seconds=60)
MAX_AHEAD = timedelta(days=3653)  # ~10 years
UPCOMING_WINDOW = timedelta(hours=24)


class DueFilter(StrEnum):
    OVERDUE = "overdue"  # PENDING, remind_at < now
    UPCOMING = "upcoming"  # PENDING, now <= remind_at <= now + 24h


def now_utc() -> datetime:
    return datetime.now(UTC)


def to_read(reminder: Reminder, now: datetime | None = None) -> ReminderRead:
    now = now or now_utc()
    read = ReminderRead.model_validate(reminder)
    read.is_overdue = read.status is ReminderStatus.PENDING and read.remind_at < now
    return read


def _get_or_404(session: Session, principal: Principal, reminder_id: uuid.UUID) -> Reminder:
    stmt = select(Reminder).where(
        Reminder.id == reminder_id, Reminder.owner_id == principal.user_id
    )
    reminder = session.scalars(stmt).one_or_none()
    if reminder is None:
        # Same answer for "missing" and "owned by someone else": no existence leak.
        raise NotFoundError("Reminder not found")
    return reminder


def _check_vehicle(session: Session, principal: Principal, vehicle_id: uuid.UUID | None) -> None:
    if vehicle_id is not None and (
        vehicle_repository.get_owned(session, principal.user_id, vehicle_id) is None
    ):
        raise DomainValidationError("vehicle_id: vehicle not found")


def _check_time(remind_at: datetime) -> None:
    now = now_utc()
    if remind_at < now - PAST_TOLERANCE:
        raise DomainValidationError("remind_at must not be in the past")
    if remind_at > now + MAX_AHEAD:
        raise DomainValidationError("remind_at must be within 10 years")


def create_reminder(session: Session, principal: Principal, data: ReminderCreate) -> Reminder:
    _check_time(data.remind_at)
    _check_vehicle(session, principal, data.vehicle_id)
    reminder = Reminder(owner_id=principal.user_id, **data.model_dump())
    session.add(reminder)
    session.commit()
    session.refresh(reminder)
    logger.info("audit reminder.created reminder_id=%s", reminder.id)
    return reminder


def list_reminders(
    session: Session,
    principal: Principal,
    *,
    status: ReminderStatus | None,
    reminder_type: ReminderType | None,
    vehicle_id: uuid.UUID | None,
    due: DueFilter | None,
    limit: int,
    offset: int,
    now: datetime | None = None,
) -> tuple[list[Reminder], int]:
    now = now or now_utc()
    conds = [Reminder.owner_id == principal.user_id]
    if status is not None:
        conds.append(Reminder.status == status)
    if reminder_type is not None:
        conds.append(Reminder.reminder_type == reminder_type)
    if vehicle_id is not None:
        conds.append(Reminder.vehicle_id == vehicle_id)
    if due is DueFilter.OVERDUE:
        conds += [Reminder.status == ReminderStatus.PENDING, Reminder.remind_at < now]
    elif due is DueFilter.UPCOMING:
        conds += [
            Reminder.status == ReminderStatus.PENDING,
            Reminder.remind_at >= now,
            Reminder.remind_at <= now + UPCOMING_WINDOW,
        ]
    total = session.scalar(select(func.count()).select_from(Reminder).where(*conds))
    stmt = (
        select(Reminder)
        .where(*conds)
        .order_by(Reminder.remind_at, Reminder.id)
        .limit(limit)
        .offset(offset)
    )
    return list(session.scalars(stmt)), int(total or 0)


def get_reminder(session: Session, principal: Principal, reminder_id: uuid.UUID) -> Reminder:
    return _get_or_404(session, principal, reminder_id)


def update_reminder(
    session: Session, principal: Principal, reminder_id: uuid.UUID, patch: ReminderUpdate
) -> Reminder:
    reminder = _get_or_404(session, principal, reminder_id)
    changes = patch.changes()
    if "vehicle_id" in changes:
        _check_vehicle(session, principal, patch.vehicle_id)
    new_status = changes.get("status", reminder.status)
    # A (re)scheduled pending reminder must point to the future.
    if "remind_at" in changes and new_status is ReminderStatus.PENDING:
        _check_time(patch.remind_at)  # type: ignore[arg-type]
    for name, value in changes.items():
        setattr(reminder, name, value)
    if "status" in changes:
        reminder.completed_at = None  # PENDING / CANCELLED are never "completed"
    session.commit()
    session.refresh(reminder)
    logger.info(
        "audit reminder.updated reminder_id=%s fields=%s", reminder.id, ",".join(sorted(changes))
    )
    return reminder


def complete_reminder(session: Session, principal: Principal, reminder_id: uuid.UUID) -> Reminder:
    """PENDING -> COMPLETED. Idempotent for COMPLETED; CANCELLED must be reopened first."""
    reminder = _get_or_404(session, principal, reminder_id)
    if reminder.status is ReminderStatus.COMPLETED:
        return reminder
    if reminder.status is ReminderStatus.CANCELLED:
        raise ConflictError("A cancelled reminder cannot be completed; reopen it first")
    reminder.status = ReminderStatus.COMPLETED
    reminder.completed_at = now_utc()
    session.commit()
    session.refresh(reminder)
    logger.info("audit reminder.completed reminder_id=%s", reminder.id)
    return reminder


def delete_reminder(session: Session, principal: Principal, reminder_id: uuid.UUID) -> None:
    """Confirmed hard delete (owner decision): personal data the user can remove."""
    reminder = _get_or_404(session, principal, reminder_id)
    session.delete(reminder)
    session.commit()
    logger.info("audit reminder.deleted reminder_id=%s", reminder_id)
