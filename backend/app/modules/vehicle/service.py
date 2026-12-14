"""Vehicle status use case: turns adapter readings into the public status DTO."""

import logging
from datetime import UTC, datetime

from app.adapters.vehicle.base import (
    AdapterType,
    AdapterUnavailableError,
    ConnectionState,
    VehicleAdapter,
)
from app.adapters.vehicle.simulator import SimulatorMode, VehicleSimulator
from app.modules.vehicle.domain import (
    REASON_DISCONNECTED,
    REASON_ERROR,
    REASON_NOT_SUPPORTED,
    STATUS_FIELDS,
)
from app.modules.vehicle.schemas import StatusField, VehicleStatusResponse, VehicleSummary

logger = logging.getLogger(__name__)


def build_status(adapter: VehicleAdapter) -> VehicleStatusResponse:
    is_sim = adapter.adapter_type is AdapterType.SIMULATOR
    info = adapter.vehicle_info
    now = datetime.now(UTC)

    values: dict[str, object] = {}
    read_at: datetime | None = None
    unavailable_reason: str | None = None
    try:
        reading = adapter.read_status()
        values = dict(reading.values)
        read_at = reading.read_at
    except AdapterUnavailableError:
        unavailable_reason = (
            REASON_ERROR
            if adapter.connection_state is ConnectionState.ERROR
            else REASON_DISCONNECTED
        )
        logger.info("Vehicle adapter unavailable: %s", adapter.connection_state.value)

    fields: dict[str, StatusField] = {}
    for key, unit in STATUS_FIELDS.items():
        if unavailable_reason is not None:
            reason: str | None = unavailable_reason
        elif key not in adapter.supported_fields or key not in values:
            reason = REASON_NOT_SUPPORTED
        else:
            reason = None
        available = reason is None
        fields[key] = StatusField(
            value=values.get(key) if available else None,  # type: ignore[arg-type]
            unit=unit,
            available=available,
            source=adapter.adapter_type,
            is_simulated=is_sim,
            updated_at=read_at if available else None,
            reason=reason,
        )

    sim_mode: SimulatorMode | None = None
    if isinstance(adapter, VehicleSimulator):
        sim_mode = adapter.mode

    return VehicleStatusResponse(
        vehicle=VehicleSummary(
            display_name=info.display_name,
            make=info.make,
            model=info.model,
            year=info.year,
            fuel_type=info.fuel_type,
            adapter_type=adapter.adapter_type,
            is_simulated=is_sim,
        ),
        data_source=adapter.adapter_type,
        is_simulated=is_sim,
        connection=adapter.connection_state,
        simulator_mode=sim_mode,
        generated_at=now,
        fields=fields,
    )
