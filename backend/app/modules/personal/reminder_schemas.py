"""DTOs for the reminders API.

Request models use ``extra="forbid"`` so ``owner_id``/``user_id``/``id``/
``completed_at`` ... are rejected (422). Ownership comes from the principal.
``remind_at`` must carry a UTC offset (owner decision): naive values are 422.
"""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.core.text import NoControlChars
from app.models.reminder import ReminderStatus, ReminderType

Title = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200), NoControlChars
]
Description = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=2000), NoControlChars
]


def _to_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    # SQLite returns naive values that are UTC by construction (we always store UTC).
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _empty_to_none(value: str | None) -> str | None:
    return value or None


class ReminderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Title
    description: Description | None = None
    reminder_type: ReminderType = ReminderType.GENERAL
    remind_at: AwareDatetime
    vehicle_id: uuid.UUID | None = None

    _desc = field_validator("description")(_empty_to_none)
    _utc = field_validator("remind_at")(_to_utc)


# Fields that exist in the table but must never be null.
_NON_NULLABLE = ("title", "reminder_type", "remind_at", "status")


class ReminderUpdate(BaseModel):
    """Partial update: only fields present in the body change.

    ``status`` may be set to PENDING (reopen) or CANCELLED; completing goes
    through ``POST /api/reminders/{id}/complete``.
    """

    model_config = ConfigDict(extra="forbid")

    title: Title | None = None
    description: Description | None = None
    reminder_type: ReminderType | None = None
    remind_at: AwareDatetime | None = None
    vehicle_id: uuid.UUID | None = None
    status: ReminderStatus | None = None

    _desc = field_validator("description")(_empty_to_none)
    _utc = field_validator("remind_at")(_to_utc)

    @model_validator(mode="after")
    def _validate_patch(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        for name in _NON_NULLABLE:
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        if self.status is ReminderStatus.COMPLETED:
            raise ValueError("Use POST /api/reminders/{id}/complete to complete a reminder")
        return self

    def changes(self) -> dict[str, object]:
        return {name: getattr(self, name) for name in self.model_fields_set}


class ReminderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    vehicle_id: uuid.UUID | None
    title: str
    description: str | None
    reminder_type: ReminderType
    remind_at: datetime
    status: ReminderStatus
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    # Server-computed at response time: PENDING and remind_at already passed.
    is_overdue: bool = False

    _utc = field_validator("remind_at", "completed_at", "created_at", "updated_at")(_to_utc)


class ReminderList(BaseModel):
    items: list[ReminderRead]
    total: int
    limit: int
    offset: int
