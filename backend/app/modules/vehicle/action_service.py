"""Vehicle control use case and action history.

Flow for every control request:

    principal -> ownership (404) -> PENDING record (committed)
      -> SafetyPolicy.check_request        -> REJECTED (422)
      -> adapter ready? read current state -> FAILED   (503)
      -> SafetyPolicy.resolve (limits)     -> REJECTED (422)
      -> adapter.apply_comfort + read-back verification -> FAILED (503) / SUCCESS (201)

Guarantees:
- SUCCESS is written only after the adapter applied AND read back the change.
- If the SUCCESS record cannot be written, the simulator change is compensated
  (restored) and the request fails; the record stays PENDING.
- PENDING records older than ``STALE_AFTER`` are reconciled to FAILED
  (reason STALE_PENDING) before any history read / new action / deletion.
- Logs and stored data contain action names, ids and sanitized numbers only.
"""

import logging
import uuid
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import status
from sqlalchemy import func, select, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.adapters.vehicle.base import (
    AdapterCommandError,
    AdapterType,
    AdapterUnavailableError,
    ConnectionState,
    VehicleInfo,
)
from app.adapters.vehicle.registry import SimulatorRegistry
from app.adapters.vehicle.simulator import SimulatorMode, VehicleSimulator
from app.core.auth import Principal
from app.core.errors import ActionNotCompletedError, ConflictError, NotFoundError
from app.models import ActionStatus, Vehicle, VehicleActionHistory
from app.modules.vehicle import repository
from app.modules.vehicle.action_schemas import ActionRead, ActionRequest
from app.modules.vehicle.safety import PolicyResult, SafetyPolicy, sanitize_parameters
from app.modules.vehicle.schemas import VehicleStatusResponse
from app.modules.vehicle.service import build_status

logger = logging.getLogger(__name__)

STALE_AFTER = timedelta(seconds=30)
policy = SafetyPolicy()


def _now() -> datetime:
    return datetime.now(UTC)


def owned_vehicle(session: Session, principal: Principal, vehicle_id: uuid.UUID) -> Vehicle:
    vehicle = repository.get_owned(session, principal.user_id, vehicle_id)
    if vehicle is None:
        raise NotFoundError("Vehicle not found")
    return vehicle


def simulator_for(registry: SimulatorRegistry, vehicle: Vehicle) -> VehicleSimulator:
    info = VehicleInfo(
        display_name=vehicle.display_name,
        make=vehicle.make,
        model=vehicle.model,
        year=vehicle.year,
        fuel_type=vehicle.fuel_type.value,
    )
    return registry.get(vehicle.id, info, ConnectionState(vehicle.connection_status))


def reconcile_stale_pending(session: Session, vehicle_id: uuid.UUID | None = None) -> int:
    """Mark PENDING records that can no longer complete as FAILED. Returns count."""
    now = _now()
    stmt = (
        update(VehicleActionHistory)
        .where(
            VehicleActionHistory.status == ActionStatus.PENDING,
            VehicleActionHistory.created_at < now - STALE_AFTER,
        )
        .values(
            status=ActionStatus.FAILED,
            completed_at=now,
            result={
                "reason_code": "STALE_PENDING",
                "message": "Action did not complete; outcome could not be confirmed.",
            },
        )
        .execution_options(synchronize_session=False)
    )
    if vehicle_id is not None:
        stmt = stmt.where(VehicleActionHistory.vehicle_id == vehicle_id)
    count = session.execute(stmt).rowcount or 0
    session.commit()
    if count:
        logger.warning("Reconciled %d stale PENDING vehicle action(s) to FAILED", count)
    return count


def _finish(
    session: Session, record: VehicleActionHistory, st: ActionStatus, result: dict[str, Any]
) -> None:
    record.status = st
    record.result = result
    record.completed_at = _now()
    session.commit()
    logger.info(
        "audit vehicle.action action=%s status=%s action_id=%s vehicle_id=%s",
        record.action,
        st.value,
        record.id,
        record.vehicle_id,
    )


def _not_completed(
    session: Session,
    record: VehicleActionHistory,
    st: ActionStatus,
    http_status: int,
    reason_code: str,
    message: str,
) -> ActionNotCompletedError:
    _finish(session, record, st, {"reason_code": reason_code, "message": message})
    payload = ActionRead.model_validate(record).model_dump(mode="json")
    return ActionNotCompletedError(http_status, message, payload)


def _rejected(session: Session, record: VehicleActionHistory, res: PolicyResult) -> Exception:
    assert res.reason is not None  # noqa: S101 - invariant of REJECTED results
    return _not_completed(
        session,
        record,
        ActionStatus.REJECTED,
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        res.reason.value,
        res.message,
    )


def perform_action(
    session: Session,
    principal: Principal,
    registry: SimulatorRegistry,
    vehicle_id: uuid.UUID,
    request: ActionRequest,
    correlation_id: str,
) -> VehicleActionHistory:
    vehicle = owned_vehicle(session, principal, vehicle_id)  # 404 before anything is recorded
    reconcile_stale_pending(session, vehicle.id)

    record = VehicleActionHistory(
        vehicle_id=vehicle.id,
        user_id=principal.user_id,
        action=request.action,
        parameters=sanitize_parameters(request.action, request.parameters),
        adapter_type=vehicle.adapter_type,
        status=ActionStatus.PENDING,
        correlation_id=correlation_id[:64],
        created_at=_now(),
    )
    session.add(record)
    session.commit()  # durable PENDING before touching the adapter

    checked = policy.check_request(vehicle.adapter_type, request.action, request.parameters)
    if not checked.allowed:
        raise _rejected(session, record, checked)
    if vehicle.adapter_type is not AdapterType.SIMULATOR:  # pragma: no cover - policy guards
        raise _rejected(session, record, checked)

    adapter = simulator_for(registry, vehicle)
    try:
        before = adapter.read_comfort()  # also the readiness check
        resolved = policy.resolve(checked, before)
        if not resolved.allowed:
            raise _rejected(session, record, resolved)
        after = before if resolved.change is None else adapter.apply_comfort(resolved.change)
    except AdapterUnavailableError:
        raise _not_completed(
            session,
            record,
            ActionStatus.FAILED,
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "ADAPTER_UNAVAILABLE",
            "Vehicle adapter is not connected.",
        ) from None
    except AdapterCommandError:
        raise _not_completed(
            session,
            record,
            ActionStatus.FAILED,
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "ADAPTER_COMMAND_FAILED",
            "Vehicle adapter could not execute the action.",
        ) from None
    except ActionNotCompletedError:
        raise
    except DBAPIError:
        raise  # DB failure: record stays PENDING (reconciled later); 503 handler
    except Exception as exc:
        logger.exception("Unexpected error executing vehicle action: %s", type(exc).__name__)
        raise _not_completed(
            session,
            record,
            ActionStatus.FAILED,
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "INTERNAL_ERROR",
            "Internal server error",
        ) from None

    if not policy.verify(resolved.change, after):
        raise _not_completed(
            session,
            record,
            ActionStatus.FAILED,
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "VERIFICATION_FAILED",
            "Vehicle adapter did not confirm the requested change.",
        )

    try:
        _finish(session, record, ActionStatus.SUCCESS, {"state": asdict(after)})
    except DBAPIError:
        session.rollback()
        if resolved.change is not None:
            adapter.restore_comfort(before)  # never leave an unrecorded change applied
            logger.error("Action result not recorded; simulator change compensated")
        raise
    return record


def list_actions(
    session: Session,
    principal: Principal,
    vehicle_id: uuid.UUID,
    limit: int,
    offset: int,
    status_filter: ActionStatus | None,
    since: datetime | None,
    until: datetime | None,
) -> tuple[list[VehicleActionHistory], int]:
    vehicle = owned_vehicle(session, principal, vehicle_id)
    reconcile_stale_pending(session, vehicle.id)
    conditions = [VehicleActionHistory.vehicle_id == vehicle.id]
    if status_filter is not None:
        conditions.append(VehicleActionHistory.status == status_filter)
    if since is not None:
        conditions.append(VehicleActionHistory.created_at >= since)
    if until is not None:
        conditions.append(VehicleActionHistory.created_at < until)
    total = session.scalar(
        select(func.count()).select_from(VehicleActionHistory).where(*conditions)
    )
    stmt = (
        select(VehicleActionHistory)
        .where(*conditions)
        .order_by(VehicleActionHistory.created_at.desc(), VehicleActionHistory.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(session.scalars(stmt)), int(total or 0)


def get_action(
    session: Session, principal: Principal, vehicle_id: uuid.UUID, action_id: uuid.UUID
) -> VehicleActionHistory:
    vehicle = owned_vehicle(session, principal, vehicle_id)
    reconcile_stale_pending(session, vehicle.id)
    record = session.scalars(
        select(VehicleActionHistory).where(
            VehicleActionHistory.id == action_id, VehicleActionHistory.vehicle_id == vehicle.id
        )
    ).one_or_none()
    if record is None:
        raise NotFoundError("Action not found")
    return record


def vehicle_status(
    session: Session, principal: Principal, registry: SimulatorRegistry, vehicle_id: uuid.UUID
) -> VehicleStatusResponse:
    vehicle = owned_vehicle(session, principal, vehicle_id)
    if vehicle.adapter_type is not AdapterType.SIMULATOR:  # pragma: no cover - Phase A
        raise NotFoundError("Vehicle not found")
    return build_status(simulator_for(registry, vehicle))


def set_connection(
    session: Session,
    principal: Principal,
    registry: SimulatorRegistry,
    vehicle_id: uuid.UUID,
    connected: bool,
) -> Vehicle:
    """Connect/disconnect the vehicle's SIMULATOR adapter and persist the state."""
    vehicle = owned_vehicle(session, principal, vehicle_id)
    sim = simulator_for(registry, vehicle)
    if connected:
        sim.connect()
    else:
        sim.disconnect()
    vehicle.connection_status = sim.connection_state
    session.commit()
    session.refresh(vehicle)
    logger.info(
        "audit vehicle.connection vehicle_id=%s state=%s", vehicle.id, sim.connection_state.value
    )
    return vehicle


def set_simulator_mode(
    session: Session,
    principal: Principal,
    registry: SimulatorRegistry,
    vehicle_id: uuid.UUID,
    mode: SimulatorMode,
) -> VehicleStatusResponse:
    """Simulation scenario control (park/drive) for the vehicle's SIMULATOR.
    Not a vehicle control action: it only changes the simulated scenario."""
    vehicle = owned_vehicle(session, principal, vehicle_id)
    sim = simulator_for(registry, vehicle)
    try:
        sim.set_mode(mode)
    except ValueError as exc:
        raise ConflictError(str(exc)) from exc
    return build_status(sim)
