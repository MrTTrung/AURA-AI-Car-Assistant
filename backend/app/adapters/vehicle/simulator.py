"""Deterministic Vehicle Simulator (adapter type SIMULATOR).

Everything produced here is SIMULATED data. It must always be labelled as such
wherever it is displayed. The simulator never touches real hardware.

Behaviour:
- Deterministic initial state (see ``INITIAL_STATE``).
- Time-driven updates using an injectable clock, so tests are reproducible.
- Modes: PARKED (engine off) and DRIVING (deterministic speed profile).
- Connection control: connect / disconnect / inject fault / reset.
"""

import math
import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from enum import StrEnum

from app.adapters.vehicle.base import (
    AdapterReading,
    AdapterType,
    AdapterUnavailableError,
    ConnectionState,
    VehicleAdapter,
    VehicleInfo,
)

Clock = Callable[[], datetime]


def utc_now() -> datetime:
    return datetime.now(UTC)


class SimulatorMode(StrEnum):
    PARKED = "PARKED"
    DRIVING = "DRIVING"


# Physical constants of the simulated (gasoline) sedan.
TANK_CAPACITY_L = 50.0
CONSUMPTION_L_PER_100KM = 7.0
IDLE_RPM = 800
MAX_RPM = 4500
AMBIENT_TEMP_C = 28.0
OPERATING_TEMP_C = 90.0
DRIVE_CYCLE_S = 120.0
MAX_STEP_S = 1.0
MAX_CATCHUP_S = 600.0  # cap catch-up after long idle gaps

SUPPORTED_FIELDS = frozenset(
    {
        "speed_kmh",
        "engine_rpm",
        "fuel_level_pct",
        "battery_voltage_v",
        "engine_temp_c",
        "odometer_km",
        "climate_power",
        "climate_target_c",
        "media_volume",
    }
)


@dataclass(frozen=True)
class SimulatorState:
    mode: SimulatorMode
    speed_kmh: float
    engine_rpm: int
    fuel_level_pct: float
    battery_voltage_v: float
    engine_temp_c: float
    odometer_km: float
    climate_power: bool
    climate_target_c: float
    media_volume: int
    drive_elapsed_s: float


INITIAL_STATE = SimulatorState(
    mode=SimulatorMode.PARKED,
    speed_kmh=0.0,
    engine_rpm=0,
    fuel_level_pct=62.0,
    battery_voltage_v=12.6,
    engine_temp_c=AMBIENT_TEMP_C,
    odometer_km=12_000.0,
    climate_power=False,
    climate_target_c=24.0,
    media_volume=10,
    drive_elapsed_s=0.0,
)

SIMULATED_VEHICLE = VehicleInfo(
    display_name="AURA Simulator Sedan",
    make="AURA",
    model="Simulator Sedan",
    year=2026,
    fuel_type="GASOLINE",
)


def _target_speed(drive_elapsed_s: float) -> float:
    """Deterministic city-drive profile oscillating between 20 and 80 km/h."""
    return 50.0 + 30.0 * math.sin(2 * math.pi * drive_elapsed_s / DRIVE_CYCLE_S)


def _step(state: SimulatorState, dt: float) -> SimulatorState:
    if state.mode is SimulatorMode.DRIVING:
        elapsed = state.drive_elapsed_s + dt
        target = _target_speed(elapsed)
        # First-order lag toward target speed (time constant ~3 s).
        speed = state.speed_kmh + (target - state.speed_kmh) * min(1.0, dt / 3.0)
        distance_km = speed * dt / 3600.0
        fuel_used_pct = distance_km * CONSUMPTION_L_PER_100KM / 100.0 / TANK_CAPACITY_L * 100.0
        fuel = max(0.0, state.fuel_level_pct - fuel_used_pct)
        if fuel <= 0.0:
            # Out of fuel: the simulated engine stops.
            return replace(
                state,
                mode=SimulatorMode.PARKED,
                speed_kmh=0.0,
                engine_rpm=0,
                fuel_level_pct=0.0,
                battery_voltage_v=12.4,
            )
        rpm = int(min(MAX_RPM, IDLE_RPM + speed * 30))
        temp = state.engine_temp_c + (OPERATING_TEMP_C - state.engine_temp_c) * min(1.0, dt / 60)
        return replace(
            state,
            speed_kmh=speed,
            engine_rpm=rpm,
            fuel_level_pct=fuel,
            battery_voltage_v=14.2,
            engine_temp_c=temp,
            odometer_km=state.odometer_km + distance_km,
            drive_elapsed_s=elapsed,
        )
    # PARKED: engine off, cooling toward ambient.
    temp = state.engine_temp_c + (AMBIENT_TEMP_C - state.engine_temp_c) * min(1.0, dt / 300)
    return replace(state, speed_kmh=0.0, engine_rpm=0, battery_voltage_v=12.6, engine_temp_c=temp)


class VehicleSimulator(VehicleAdapter):
    adapter_type = AdapterType.SIMULATOR

    def __init__(self, clock: Clock = utc_now) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._state = INITIAL_STATE
        self._connection = ConnectionState.CONNECTED
        self._last_update = clock()

    # --- VehicleAdapter -------------------------------------------------
    @property
    def vehicle_info(self) -> VehicleInfo:
        return SIMULATED_VEHICLE

    @property
    def connection_state(self) -> ConnectionState:
        return self._connection

    @property
    def supported_fields(self) -> frozenset[str]:
        return SUPPORTED_FIELDS

    def read_status(self) -> AdapterReading:
        with self._lock:
            self._advance()
            if self._connection is not ConnectionState.CONNECTED:
                raise AdapterUnavailableError(f"Simulator is {self._connection.value}")
            s = self._state
            return AdapterReading(
                values={
                    "speed_kmh": round(s.speed_kmh, 1),
                    "engine_rpm": s.engine_rpm,
                    "fuel_level_pct": round(s.fuel_level_pct, 2),
                    "battery_voltage_v": round(s.battery_voltage_v, 2),
                    "engine_temp_c": round(s.engine_temp_c, 1),
                    "odometer_km": round(s.odometer_km, 2),
                    "climate_power": s.climate_power,
                    "climate_target_c": s.climate_target_c,
                    "media_volume": s.media_volume,
                },
                read_at=self._last_update,
                extra={"mode": s.mode.value},
            )

    # --- Simulator controls (dev/test only) -----------------------------
    @property
    def mode(self) -> SimulatorMode:
        return self._state.mode

    def connect(self) -> None:
        with self._lock:
            self._advance()
            self._connection = ConnectionState.CONNECTED

    def disconnect(self) -> None:
        with self._lock:
            self._advance()
            self._connection = ConnectionState.DISCONNECTED

    def inject_fault(self) -> None:
        with self._lock:
            self._advance()
            self._connection = ConnectionState.ERROR

    def set_mode(self, mode: SimulatorMode) -> None:
        with self._lock:
            self._advance()
            if mode is SimulatorMode.DRIVING and self._state.fuel_level_pct <= 0:
                raise ValueError("Cannot start driving: simulated fuel tank is empty.")
            self._state = replace(self._state, mode=mode)

    def reset(self) -> None:
        with self._lock:
            self._state = INITIAL_STATE
            self._connection = ConnectionState.CONNECTED
            self._last_update = self._clock()

    # --- internals ------------------------------------------------------
    def _advance(self) -> None:
        """Advance physics to 'now'. The vehicle keeps 'running' even while the
        data link is disconnected; only the readings become unavailable."""
        now = self._clock()
        remaining = min((now - self._last_update).total_seconds(), MAX_CATCHUP_S)
        state = self._state
        while remaining > 1e-9:
            dt = min(MAX_STEP_S, remaining)
            state = _step(state, dt)
            remaining -= dt
        self._state = state
        self._last_update = now
