from datetime import datetime

from pydantic import BaseModel, Field

from app.adapters.vehicle.base import AdapterType, ConnectionState
from app.adapters.vehicle.simulator import SimulatorMode

FieldValue = float | int | bool | str | None


class StatusField(BaseModel):
    """One vehicle status value with availability, source and timestamp.

    ``value`` is null whenever ``available`` is false: we never fabricate data.
    """

    value: FieldValue
    unit: str | None
    available: bool
    source: AdapterType
    is_simulated: bool
    updated_at: datetime | None
    reason: str | None = Field(
        default=None, description="Why the value is unavailable (e.g. NOT_SUPPORTED)."
    )


class VehicleSummary(BaseModel):
    display_name: str
    make: str | None
    model: str | None
    year: int | None
    fuel_type: str
    adapter_type: AdapterType
    is_simulated: bool


class VehicleStatusResponse(BaseModel):
    vehicle: VehicleSummary
    data_source: AdapterType
    is_simulated: bool
    connection: ConnectionState
    simulator_mode: SimulatorMode | None = None
    generated_at: datetime
    fields: dict[str, StatusField]


class SimulatorModeRequest(BaseModel):
    mode: SimulatorMode
