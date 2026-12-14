"""DTOs for vehicle control actions and their history."""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    StringConstraints,
    field_validator,
)

from app.adapters.vehicle.base import AdapterType
from app.models.action import ActionStatus


def _as_utc(value: datetime) -> datetime:
    # SQLite returns naive datetimes; values are always stored in UTC.
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


UtcDatetime = Annotated[datetime, AfterValidator(_as_utc)]

ActionName = Annotated[str, StringConstraints(pattern=r"^[A-Z][A-Z0-9_]{0,63}$")]


class ActionRequest(BaseModel):
    """Client input. Everything else (user, owner, status, adapter, result,
    timestamps) is decided by the server: extra fields are rejected (422)."""

    model_config = ConfigDict(extra="forbid")

    action: ActionName
    parameters: dict[str, JsonValue] = Field(default_factory=dict, max_length=10)

    @field_validator("parameters")
    @classmethod
    def _short_keys(cls, value: dict[str, Any]) -> dict[str, Any]:
        if any(len(k) == 0 or len(k) > 64 for k in value):
            raise ValueError("parameter names must be 1-64 characters")
        return value


class ActionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    vehicle_id: uuid.UUID
    action: str
    parameters: dict[str, Any]
    adapter_type: AdapterType
    status: ActionStatus
    result: dict[str, Any] | None
    correlation_id: str
    created_at: UtcDatetime
    completed_at: UtcDatetime | None


class ActionList(BaseModel):
    items: list[ActionRead]
    total: int
    limit: int
    offset: int
