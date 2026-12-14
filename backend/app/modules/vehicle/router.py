"""Vehicle Simulator API (development/demo only).

These endpoints expose the SIMULATOR adapter only. They contain no personal
data and never reach real hardware. Real-vehicle endpoints
(``/api/vehicle/{id}/...``) will require authentication and ownership checks.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.adapters.vehicle.simulator import VehicleSimulator
from app.modules.vehicle.schemas import SimulatorModeRequest, VehicleStatusResponse
from app.modules.vehicle.service import build_status

router = APIRouter(prefix="/api/simulator", tags=["simulator"])


def get_simulator(request: Request) -> VehicleSimulator:
    return request.app.state.simulator


SimulatorDep = Annotated[VehicleSimulator, Depends(get_simulator)]


@router.get("/status", response_model=VehicleStatusResponse)
def get_status(sim: SimulatorDep) -> VehicleStatusResponse:
    """Current SIMULATED vehicle status. Every field is labelled ``SIMULATOR``."""
    return build_status(sim)


@router.post("/connect", response_model=VehicleStatusResponse)
def connect(sim: SimulatorDep) -> VehicleStatusResponse:
    sim.connect()
    return build_status(sim)


@router.post("/disconnect", response_model=VehicleStatusResponse)
def disconnect(sim: SimulatorDep) -> VehicleStatusResponse:
    sim.disconnect()
    return build_status(sim)


@router.post("/fault", response_model=VehicleStatusResponse)
def inject_fault(sim: SimulatorDep) -> VehicleStatusResponse:
    """Simulate an adapter fault (connection state ERROR)."""
    sim.inject_fault()
    return build_status(sim)


@router.post("/mode", response_model=VehicleStatusResponse)
def set_mode(body: SimulatorModeRequest, sim: SimulatorDep) -> VehicleStatusResponse:
    try:
        sim.set_mode(body.mode)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return build_status(sim)


@router.post("/reset", response_model=VehicleStatusResponse)
def reset(sim: SimulatorDep) -> VehicleStatusResponse:
    sim.reset()
    return build_status(sim)
