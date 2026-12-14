"""Vehicle profile use cases. Ownership is enforced here for every operation."""

import logging
import uuid
from decimal import Decimal

from sqlalchemy import Uuid, bindparam, exists, select, text, update
from sqlalchemy.orm import Session

from app.adapters.vehicle.registry import SimulatorRegistry
from app.core.auth import Principal
from app.core.errors import ConflictError, DomainValidationError, NotFoundError
from app.models import FuelType, Reminder, Vehicle, VehicleActionHistory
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


HAS_HISTORY_MESSAGE = (
    "This vehicle has action history and cannot be deleted. "
    "Deactivate it instead (POST /api/vehicles/{id}/deactivate)."
)


def delete_vehicle(
    session: Session, principal: Principal, vehicle_id: uuid.UUID, registry: SimulatorRegistry
) -> None:
    """Physically delete a vehicle only if it has NO action history.

    Action history (SUCCESS / FAILED / REJECTED / PENDING) is never deleted or
    modified by this operation; a vehicle with history answers 409 and should be
    deactivated instead (the history FK is RESTRICT as a database-level safety net).
    Reminders linked to a deleted vehicle are kept, unlinked.
    """
    vehicle = _get_or_404(session, principal, vehicle_id)
    has_history = session.scalar(
        select(exists().where(VehicleActionHistory.vehicle_id == vehicle.id))
    )
    if has_history:
        raise ConflictError(HAS_HISTORY_MESSAGE)
    # Reminders belong to the user: keep them, unlinked (owner decision, Task 6).
    # Done explicitly in the same transaction rather than relying on the FK's
    # ON DELETE SET NULL, which SQLite only applies when foreign keys are enabled.
    session.execute(
        update(Reminder)
        .where(Reminder.vehicle_id == vehicle.id)
        .values(vehicle_id=None)
        .execution_options(synchronize_session=False)
    )
    session.delete(vehicle)
    session.commit()
    registry.remove(vehicle_id)
    logger.info("audit vehicle.deleted vehicle_id=%s", vehicle_id)


# ------------------------------------------------------------------ active vehicle
_LOCK_USER = text("UPDATE users SET id = id WHERE id = :uid").bindparams(
    bindparam("uid", type_=Uuid)
)


def _lock_principal(session: Session, principal: Principal) -> None:
    """Serialize active-vehicle changes per user inside the current transaction.

    A no-op UPDATE takes a row lock on PostgreSQL and the write lock on SQLite,
    so concurrent activate/deactivate requests of the same user run one after
    another. The partial unique index ``uq_vehicles_owner_active`` remains the
    final guarantee of "at most one active vehicle per owner".
    """
    session.execute(_LOCK_USER, {"uid": principal.user_id})


def get_active_vehicle(session: Session, principal: Principal) -> Vehicle | None:
    return session.scalars(
        select(Vehicle).where(Vehicle.owner_id == principal.user_id, Vehicle.is_active.is_(True))
    ).one_or_none()


def activate_vehicle(session: Session, principal: Principal, vehicle_id: uuid.UUID) -> Vehicle:
    _lock_principal(session, principal)
    vehicle = _get_or_404(session, principal, vehicle_id)
    if not vehicle.is_active:
        # Clear the previous active vehicle first (same transaction), then set the new one.
        session.execute(
            update(Vehicle)
            .where(
                Vehicle.owner_id == principal.user_id,
                Vehicle.is_active.is_(True),
                Vehicle.id != vehicle.id,
            )
            .values(is_active=False)
            .execution_options(synchronize_session=False)
        )
        vehicle.is_active = True
    session.commit()
    session.refresh(vehicle)
    logger.info("audit vehicle.activated vehicle_id=%s", vehicle.id)
    return vehicle


def deactivate_vehicle(session: Session, principal: Principal, vehicle_id: uuid.UUID) -> Vehicle:
    _lock_principal(session, principal)
    vehicle = _get_or_404(session, principal, vehicle_id)
    vehicle.is_active = False
    session.commit()
    session.refresh(vehicle)
    logger.info("audit vehicle.deactivated vehicle_id=%s", vehicle.id)
    return vehicle
