import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Index, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin


class ReminderType(StrEnum):
    GENERAL = "GENERAL"
    MAINTENANCE = "MAINTENANCE"
    FUEL_CHARGE = "FUEL_CHARGE"
    APPOINTMENT = "APPOINTMENT"
    DOCUMENT = "DOCUMENT"


class ReminderStatus(StrEnum):
    PENDING = "PENDING"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


def _enum(cls: type[StrEnum], name: str) -> Enum:
    # Portable VARCHAR + CHECK constraint (easier to evolve than native PG enums).
    return Enum(cls, name=name, native_enum=False, create_constraint=True, length=20)


class Reminder(TimestampMixin, Base):
    """In-app reminder owned by a user (owner decisions, Task 6).

    - ``remind_at`` is an absolute instant (stored UTC); clients must send an offset.
    - ``vehicle_id`` is optional; deleting the vehicle unlinks it (SET NULL) and the
      reminder itself is kept, because it belongs to the user, not to the vehicle.
    - Deleting a reminder is a confirmed hard delete; CANCELLED keeps it instead.
    - ``completed_at`` is set exactly while the status is COMPLETED (CHECK).
    """

    __tablename__ = "reminders"
    __table_args__ = (
        CheckConstraint(
            "(status = 'COMPLETED') = (completed_at IS NOT NULL)",
            name="completed_at_iff_completed",
        ),
        Index("ix_reminders_owner_status_remind_at", "owner_id", "status", "remind_at"),
        Index("ix_reminders_vehicle_id", "vehicle_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    vehicle_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("vehicles.id", ondelete="SET NULL")
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(String(2000))
    reminder_type: Mapped[ReminderType] = mapped_column(
        _enum(ReminderType, "reminder_type"), nullable=False
    )
    remind_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[ReminderStatus] = mapped_column(
        _enum(ReminderStatus, "reminder_status"),
        nullable=False,
        server_default=ReminderStatus.PENDING.value,
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
