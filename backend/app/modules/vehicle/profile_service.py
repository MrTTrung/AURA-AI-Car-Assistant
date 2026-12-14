"""Vehicle profile use cases. Ownership is enforced here for every operation."""

import logging
import uuid
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.auth import Principal
from app.core.errors import DomainValidationError, NotFoundError
from app.models import FuelType, Vehicle
from app.modules.vehicle import repository
from app.modules.vehicle.profile_schemas import VehicleCreate, VehicleUpdate

logger = logging.getLogger(__name__)

_NO_TANK = {FuelType.EV}
_NO_BATTERY = {FuelType.GASOLINE, FuelType.DIESEL}


def _check_energy(fuel_type: FuelType, tank: Decimal | None, battery: Decimal | None) -> None:
    if fuel_type in _NO_TANK and tank is not None:
        raise DomainValidationError("tank_capacity_l must be empty for an EV")
    if fuel_type in _NO_BATTERY and battery is not None:
        raise DomainValidationError(
            f"battery_capacity_kwh must be empty for a {fuel_type.value} vehicle"
        )


def _get_or_404(session: Session, principal: Principal, vehicle_id: uuid.UUID) -> Vehicle:
    vehicle = repository.get_owned(session, principal.user_id, vehicle_id)
    if vehicle is None:
        # Same answer for "missing" and "owned by someone else": no existence leak.
        raise NotFoundError("Vehicle not found")
    return vehicle


def create_vehicle(session: Session, principal: Principal, data: VehicleCreate) -> Vehicle:
    _check_energy(data.fuel_type, data.tank_capacity_l, data.battery_capacity_kwh)
    vehicle = Vehicle(owner_id=principal.user_id, **data.model_dump())
    session.add(vehicle)
    session.commit()
    session.refresh(vehicle)
    logger.info("audit vehicle.created vehicle_id=%s", vehicle.id)
    return vehicle


def list_vehicles(
    session: Session, principal: Principal, limit: int, offset: int
) -> tuple[list[Vehicle], int]:
    return repository.list_owned(session, principal.user_id, limit, offset)


def get_vehicle(session: Session, principal: Principal, vehicle_id: uuid.UUID) -> Vehicle:
    return _get_or_404(session, principal, vehicle_id)


def update_vehicle(
    session: Session, principal: Principal, vehicle_id: uuid.UUID, patch: VehicleUpdate
) -> Vehicle:
    vehicle = _get_or_404(session, principal, vehicle_id)
    changes = patch.changes()
    merged = {
        "fuel_type": changes.get("fuel_type", vehicle.fuel_type),
        "tank": changes.get("tank_capacity_l", vehicle.tank_capacity_l),
        "battery": changes.get("battery_capacity_kwh", vehicle.battery_capacity_kwh),
    }
    _check_energy(merged["fuel_type"], merged["tank"], merged["battery"])  # type: ignore[arg-type]
    for name, value in changes.items():
        setattr(vehicle, name, value)
    session.commit()
    session.refresh(vehicle)
    logger.info(
        "audit vehicle.updated vehicle_id=%s fields=%s", vehicle.id, ",".join(sorted(changes))
    )
    return vehicle


def delete_vehicle(session: Session, principal: Principal, vehicle_id: uuid.UUID) -> None:
    vehicle = _get_or_404(session, principal, vehicle_id)
    # No dependent tables (actions, status logs) exist yet. When they are added,
    # deletion must first check for unfinished actions (CLAUDE.md §5.4).
    session.delete(vehicle)
    session.commit()
    logger.info("audit vehicle.deleted vehicle_id=%s", vehicle_id)
