"""Vehicle profile CRUD API. Requires an authenticated principal."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.auth import CurrentPrincipal
from app.database.session import get_db
from app.modules.vehicle import profile_service as service
from app.modules.vehicle.profile_schemas import (
    VehicleCreate,
    VehicleList,
    VehicleRead,
    VehicleUpdate,
)

router = APIRouter(prefix="/api/vehicles", tags=["vehicles"])

DbSession = Annotated[Session, Depends(get_db)]

_ERRORS = {
    401: {"description": "Not authenticated"},
    503: {"description": "Database unavailable"},
}
_NOT_FOUND = {404: {"description": "Vehicle not found (or not owned by the caller)"}}


@router.post("", response_model=VehicleRead, status_code=status.HTTP_201_CREATED, responses=_ERRORS)
def create_vehicle(
    body: VehicleCreate, principal: CurrentPrincipal, session: DbSession
) -> VehicleRead:
    return VehicleRead.model_validate(service.create_vehicle(session, principal, body))


@router.get("", response_model=VehicleList, responses=_ERRORS)
def list_vehicles(
    principal: CurrentPrincipal,
    session: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> VehicleList:
    items, total = service.list_vehicles(session, principal, limit, offset)
    return VehicleList(
        items=[VehicleRead.model_validate(v) for v in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{vehicle_id}", response_model=VehicleRead, responses=_ERRORS | _NOT_FOUND)
def get_vehicle(
    vehicle_id: uuid.UUID, principal: CurrentPrincipal, session: DbSession
) -> VehicleRead:
    return VehicleRead.model_validate(service.get_vehicle(session, principal, vehicle_id))


@router.patch("/{vehicle_id}", response_model=VehicleRead, responses=_ERRORS | _NOT_FOUND)
def update_vehicle(
    vehicle_id: uuid.UUID, body: VehicleUpdate, principal: CurrentPrincipal, session: DbSession
) -> VehicleRead:
    return VehicleRead.model_validate(service.update_vehicle(session, principal, vehicle_id, body))


@router.delete(
    "/{vehicle_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_ERRORS
    | _NOT_FOUND
    | {
        400: {"description": "Deletion not confirmed"},
        409: {"description": "Vehicle has actions in progress"},
    },
)
def delete_vehicle(
    request: Request,
    vehicle_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: DbSession,
    confirm: Annotated[bool, Query(description="Must be true: deletion is irreversible.")] = False,
) -> Response:
    if not confirm:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Deletion must be confirmed with confirm=true",
        )
    service.delete_vehicle(session, principal, vehicle_id, request.app.state.simulators)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
