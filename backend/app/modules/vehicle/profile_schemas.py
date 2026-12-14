"""DTOs for the vehicle profile API.

Request models use ``extra="forbid"``: any attempt to send ``owner_id``,
``user_id``, ``id``, ``is_active``, ``connection_status`` ... is rejected (422).
Ownership always comes from the authenticated principal.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.adapters.vehicle.base import AdapterType, ConnectionState
from app.core.text import NoControlChars
from app.models.vehicle import FuelType

DisplayName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100), NoControlChars
]
ShortText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60), NoControlChars
]
Year = Annotated[int, Field(ge=1900, le=2100)]
Capacity = Annotated[Decimal, Field(gt=0, max_digits=6, decimal_places=2)]

# Phase A: only the simulator can back a vehicle profile (no real-car adapters yet).
SUPPORTED_ADAPTERS = frozenset({AdapterType.SIMULATOR})


def _check_adapter(value: AdapterType | None) -> AdapterType | None:
    if value is not None and value not in SUPPORTED_ADAPTERS:
        raise ValueError("Only the SIMULATOR adapter is supported in Phase A")
    return value


class VehicleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: DisplayName
    make: ShortText | None = None
    model: ShortText | None = None
    year: Year | None = None
    fuel_type: FuelType
    tank_capacity_l: Capacity | None = None
    battery_capacity_kwh: Capacity | None = None
    adapter_type: AdapterType = AdapterType.SIMULATOR

    _adapter = field_validator("adapter_type")(_check_adapter)


# Fields that exist in the table but must never be null.
_NON_NULLABLE = ("display_name", "fuel_type", "adapter_type")


class VehicleUpdate(BaseModel):
    """Partial update: only fields present in the request body are changed."""

    model_config = ConfigDict(extra="forbid")

    display_name: DisplayName | None = None
    make: ShortText | None = None
    model: ShortText | None = None
    year: Year | None = None
    fuel_type: FuelType | None = None
    tank_capacity_l: Capacity | None = None
    battery_capacity_kwh: Capacity | None = None
    adapter_type: AdapterType | None = None

    _adapter = field_validator("adapter_type")(_check_adapter)

    @model_validator(mode="after")
    def _validate_patch(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        for name in _NON_NULLABLE:
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self

    def changes(self) -> dict[str, object]:
        return {name: getattr(self, name) for name in self.model_fields_set}


class VehicleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    display_name: str
    make: str | None
    model: str | None
    year: int | None
    fuel_type: FuelType
    tank_capacity_l: float | None
    battery_capacity_kwh: float | None
    adapter_type: AdapterType
    connection_status: ConnectionState
    is_active: bool
    created_at: datetime
    updated_at: datetime


class VehicleList(BaseModel):
    items: list[VehicleRead]
    total: int
    limit: int
    offset: int


class ActiveVehicle(BaseModel):
    """``vehicle`` is null when the user has not selected an active vehicle."""

    vehicle: VehicleRead | None
