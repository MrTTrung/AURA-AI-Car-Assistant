from datetime import UTC, datetime, timedelta

import pytest

from app.adapters.vehicle.base import AdapterUnavailableError, ConnectionState
from app.adapters.vehicle.simulator import INITIAL_STATE, SimulatorMode, VehicleSimulator
from app.modules.vehicle.service import build_status


class FakeClock:
    def __init__(self) -> None:
        self.now = datetime(2026, 1, 1, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def sim(clock: FakeClock) -> VehicleSimulator:
    return VehicleSimulator(clock=clock)


def test_initial_state_is_deterministic(sim):
    v = sim.read_status().values
    assert v["speed_kmh"] == 0.0
    assert v["engine_rpm"] == 0
    assert v["fuel_level_pct"] == INITIAL_STATE.fuel_level_pct
    assert v["climate_power"] is False
    assert sim.connection_state is ConnectionState.CONNECTED


def test_parked_stays_still(sim, clock):
    clock.advance(60)
    v = sim.read_status().values
    assert v["speed_kmh"] == 0.0
    assert v["odometer_km"] == INITIAL_STATE.odometer_km


def test_driving_is_reproducible_and_consumes_fuel(clock):
    def run() -> dict:
        c = FakeClock()
        s = VehicleSimulator(clock=c)
        s.set_mode(SimulatorMode.DRIVING)
        c.advance(90)
        return s.read_status().values

    a, b = run(), run()
    assert a == b
    assert 20 <= a["speed_kmh"] <= 80
    assert a["engine_rpm"] > 800
    assert a["fuel_level_pct"] < INITIAL_STATE.fuel_level_pct
    assert a["odometer_km"] > INITIAL_STATE.odometer_km
    assert a["battery_voltage_v"] == 14.2


def test_disconnect_makes_readings_unavailable(sim):
    sim.disconnect()
    with pytest.raises(AdapterUnavailableError):
        sim.read_status()
    sim.connect()
    assert sim.read_status().values["speed_kmh"] == 0.0


def test_fault_and_reset(sim, clock):
    sim.set_mode(SimulatorMode.DRIVING)
    clock.advance(30)
    sim.inject_fault()
    assert sim.connection_state is ConnectionState.ERROR
    sim.reset()
    assert sim.connection_state is ConnectionState.CONNECTED
    assert sim.mode is SimulatorMode.PARKED
    assert sim.read_status().values["odometer_km"] == INITIAL_STATE.odometer_km


def test_long_gap_is_capped(sim, clock):
    sim.set_mode(SimulatorMode.DRIVING)
    clock.advance(10 * 24 * 3600)  # 10 days
    v = sim.read_status().values
    # catch-up limited to 600 s -> at most ~13.4 km at 80 km/h
    assert v["odometer_km"] - INITIAL_STATE.odometer_km < 14


def test_status_dto_labels_everything_as_simulator(sim):
    status = build_status(sim)
    assert status.is_simulated is True
    assert status.data_source == "SIMULATOR"
    assert status.vehicle.is_simulated is True
    for f in status.fields.values():
        assert f.source == "SIMULATOR"
        assert f.is_simulated is True


def test_unsupported_field_is_null_not_fabricated(sim):
    ev = build_status(sim).fields["ev_battery_pct"]
    assert ev.available is False
    assert ev.value is None
    assert ev.reason == "NOT_SUPPORTED"
    assert ev.updated_at is None


def test_disconnected_status_has_no_values(sim):
    sim.disconnect()
    status = build_status(sim)
    assert status.connection == "DISCONNECTED"
    assert all(f.value is None and not f.available for f in status.fields.values())
    assert {f.reason for f in status.fields.values()} == {"ADAPTER_DISCONNECTED"}

    sim.inject_fault()
    assert {f.reason for f in build_status(sim).fields.values()} == {"ADAPTER_ERROR"}
