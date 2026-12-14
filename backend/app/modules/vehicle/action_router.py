"""Per-vehicle control API: status, simulator connection, actions + history.

Routers only translate HTTP <-> service calls. Control goes through
action_service -> SafetyPolicy -> adapter; the router never touches a simulator.
"""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.adapters.vehicle.registry import SimulatorRegistry
from app.core.auth import CurrentPrincipal
from app.core.correlation import get_correlation_id
from app.database.session import get_db
from app.models import ActionStatus
from app.modules.vehicle import action_service as service
from app.modules.vehicle.action_schemas import ActionList, ActionRead, ActionRequest
from app.modules.vehicle.profile_schemas import VehicleRead
from app.modules.vehicle.schemas import SimulatorModeRequest, VehicleStatusResponse

router = APIRouter(prefix="/api/vehicles", tags=["vehicle control"])

DbSession = Annotated[Session, Depends(get_db)]


def get_registry(request: Request) -> SimulatorRegistry:
    return request.app.state.simulators


Registry = Annotated[SimulatorRegistry, Depends(get_registry)]

_COMMON = {
    401: {"description": "Not authenticated"},
    404: {"description": "Vehicle (or action) not found / not owned by the caller"},
    503: {"description": "Database or vehicle adapter unavailable"},
}
_ACTION_OUTCOMES = {
    422: {"description": "Invalid body, or action REJECTED by the SafetyPolicy (recorded)"},
    503: {"description": "Adapter unavailable: action FAILED (recorded) / database down"},
}


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


@router.get("/{vehicle_id}/status", response_model=VehicleStatusResponse, responses=_COMMON)
def get_vehicle_status(
    vehicle_id: uuid.UUID, principal: CurrentPrincipal, session: DbSession, registry: Registry
) -> VehicleStatusResponse:
    """Current status from the vehicle's adapter (SIMULATOR data is labelled)."""
    return service.vehicle_status(session, principal, registry, vehicle_id)


@router.post(
    "/{vehicle_id}/simulator/mode",
    response_model=VehicleStatusResponse,
    responses=_COMMON | {409: {"description": "Mode change impossible (e.g. empty tank)"}},
)
def set_simulator_mode(
    vehicle_id: uuid.UUID,
    body: SimulatorModeRequest,
    principal: CurrentPrincipal,
    session: DbSession,
    registry: Registry,
) -> VehicleStatusResponse:
    """SIMULATOR scenario: PARKED or DRIVING (deterministic drive profile)."""
    return service.set_simulator_mode(session, principal, registry, vehicle_id, body.mode)


@router.post("/{vehicle_id}/connect", response_model=VehicleRead, responses=_COMMON)
def connect_vehicle(
    vehicle_id: uuid.UUID, principal: CurrentPrincipal, session: DbSession, registry: Registry
) -> VehicleRead:
    return VehicleRead.model_validate(
        service.set_connection(session, principal, registry, vehicle_id, connected=True)
    )


@router.post("/{vehicle_id}/disconnect", response_model=VehicleRead, responses=_COMMON)
def disconnect_vehicle(
    vehicle_id: uuid.UUID, principal: CurrentPrincipal, session: DbSession, registry: Registry
) -> VehicleRead:
    return VehicleRead.model_validate(
        service.set_connection(session, principal, registry, vehicle_id, connected=False)
    )


@router.post(
    "/{vehicle_id}/actions",
    response_model=ActionRead,
    status_code=status.HTTP_201_CREATED,
    responses=_COMMON | _ACTION_OUTCOMES,
)
def create_action(
    vehicle_id: uuid.UUID,
    body: ActionRequest,
    principal: CurrentPrincipal,
    session: DbSession,
    registry: Registry,
) -> ActionRead:
    """Request a simulated comfort action. 201 only when the adapter confirmed it."""
    record = service.perform_action(
        session, principal, registry, vehicle_id, body, get_correlation_id()
    )
    return ActionRead.model_validate(record)


@router.get("/{vehicle_id}/actions", response_model=ActionList, responses=_COMMON)
def list_actions(
    vehicle_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
    status_filter: Annotated[ActionStatus | None, Query(alias="status")] = None,
    since: Annotated[datetime | None, Query(description="Inclusive, ISO-8601")] = None,
    until: Annotated[datetime | None, Query(description="Exclusive, ISO-8601")] = None,
) -> ActionList:
    """History of this vehicle, newest first."""
    items, total = service.list_actions(
        session, principal, vehicle_id, limit, offset, status_filter, _utc(since), _utc(until)
    )
    return ActionList(
        items=[ActionRead.model_validate(i) for i in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{vehicle_id}/actions/{action_id}", response_model=ActionRead, responses=_COMMON)
def get_action(
    vehicle_id: uuid.UUID, action_id: uuid.UUID, principal: CurrentPrincipal, session: DbSession
) -> ActionRead:
    return ActionRead.model_validate(service.get_action(session, principal, vehicle_id, action_id))
