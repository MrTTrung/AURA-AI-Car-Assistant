"""Task 5: active vehicle selection, dashboard data and deletion policy."""

import os
import threading
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session

from app.core.auth import Principal, get_current_principal
from app.core.config import DEV_PRINCIPAL_USER_ID
from app.models import Base, User, Vehicle, VehicleActionHistory
from app.modules.vehicle import profile_service

BASE = "/api/vehicles"
OTHER_USER = uuid.UUID("33333333-3333-4333-8333-333333333333")


def new_vehicle(client, name: str, fuel: str = "GASOLINE") -> str:
    r = client.post(BASE, json={"display_name": name, "fuel_type": fuel})
    assert r.status_code == 201
    return r.json()["id"]


def active_ids(engine, owner: uuid.UUID = DEV_PRINCIPAL_USER_ID) -> list[uuid.UUID]:
    with Session(engine) as s:
        return list(
            s.scalars(select(Vehicle.id).where(Vehicle.owner_id == owner, Vehicle.is_active))
        )


# ----------------------------------------------------------------- selection
def test_no_active_vehicle_initially(dev_client):
    new_vehicle(dev_client, "A")
    r = dev_client.get(f"{BASE}/active")
    assert r.status_code == 200
    assert r.json() == {"vehicle": None}


def test_activate_vehicle(dev_client, db_engine):
    a = new_vehicle(dev_client, "A")
    r = dev_client.post(f"{BASE}/{a}/activate")
    assert r.status_code == 200
    assert r.json()["is_active"] is True
    assert dev_client.get(f"{BASE}/active").json()["vehicle"]["id"] == a
    assert active_ids(db_engine) == [uuid.UUID(a)]


def test_switch_active_vehicle(dev_client, db_engine):
    a, b = new_vehicle(dev_client, "A"), new_vehicle(dev_client, "B")
    dev_client.post(f"{BASE}/{a}/activate")
    r = dev_client.post(f"{BASE}/{b}/activate")
    assert r.status_code == 200
    assert active_ids(db_engine) == [uuid.UUID(b)]
    assert dev_client.get(f"{BASE}/{a}").json()["is_active"] is False
    assert dev_client.get(f"{BASE}/active").json()["vehicle"]["id"] == b


def test_activate_is_idempotent(dev_client, db_engine):
    a = new_vehicle(dev_client, "A")
    assert dev_client.post(f"{BASE}/{a}/activate").status_code == 200
    assert dev_client.post(f"{BASE}/{a}/activate").status_code == 200
    assert active_ids(db_engine) == [uuid.UUID(a)]


def test_deactivate(dev_client, db_engine):
    a = new_vehicle(dev_client, "A")
    dev_client.post(f"{BASE}/{a}/activate")
    r = dev_client.post(f"{BASE}/{a}/deactivate")
    assert r.status_code == 200 and r.json()["is_active"] is False
    assert dev_client.get(f"{BASE}/active").json() == {"vehicle": None}
    assert dev_client.post(f"{BASE}/{a}/deactivate").status_code == 200  # idempotent
    assert active_ids(db_engine) == []


def test_cannot_activate_other_users_vehicle(dev_client, dev_app, db_engine):
    mine = new_vehicle(dev_client, "Mine")
    dev_client.post(f"{BASE}/{mine}/activate")
    with Session(db_engine) as s:
        s.add(User(id=OTHER_USER, display_name="Other"))
        s.commit()
    dev_app.dependency_overrides[get_current_principal] = lambda: Principal(OTHER_USER, "dev")
    try:
        assert dev_client.post(f"{BASE}/{mine}/activate").status_code == 404
        assert dev_client.post(f"{BASE}/{mine}/deactivate").status_code == 404
        assert dev_client.get(f"{BASE}/active").json() == {"vehicle": None}  # not leaked
        theirs = new_vehicle(dev_client, "Theirs")
        assert dev_client.post(f"{BASE}/{theirs}/activate").status_code == 200
    finally:
        dev_app.dependency_overrides.clear()
    # Each user has their own active vehicle; mine was not touched.
    assert active_ids(db_engine) == [uuid.UUID(mine)]
    assert active_ids(db_engine, OTHER_USER) == [uuid.UUID(theirs)]


def test_activation_ignores_ownership_hints(dev_client, db_engine):
    a = new_vehicle(dev_client, "A")
    r = dev_client.post(
        f"{BASE}/{a}/activate",
        params={"user_id": str(OTHER_USER), "owner_id": str(OTHER_USER)},
        headers={"X-User-Id": str(OTHER_USER)},
    )
    assert r.status_code == 200
    assert active_ids(db_engine) == [uuid.UUID(a)]
    assert active_ids(db_engine, OTHER_USER) == []


def test_activate_unknown_or_malformed_id(dev_client):
    assert dev_client.post(f"{BASE}/{uuid.uuid4()}/activate").status_code == 404
    assert dev_client.post(f"{BASE}/not-a-uuid/activate").status_code == 422


def test_active_route_is_not_shadowed_by_vehicle_id(dev_client):
    # "/active" must not be parsed as a vehicle UUID (would be 422).
    assert dev_client.get(f"{BASE}/active").status_code == 200


# ----------------------------------------------------------------- concurrency
def _sqlite_engine(tmp_path: Path):
    engine = create_engine(
        f"sqlite:///{(tmp_path / 'c.db').as_posix()}",
        connect_args={"check_same_thread": False, "timeout": 30},
        pool_size=20,
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _record):  # noqa: ANN001
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    return engine


def test_concurrent_activation_keeps_exactly_one_active(tmp_path: Path):
    """Separate threads and connections on a file database.

    SQLite serialises writers, so this guards against errors/deadlocks; the race the
    per-user row lock prevents only exists on PostgreSQL (see the test below).
    """
    _run_concurrent_activation(_sqlite_engine(tmp_path))


@pytest.mark.skipif(
    not os.environ.get("AURA_TEST_DATABASE_URL"),
    reason="AURA_TEST_DATABASE_URL not set (disposable PostgreSQL database)",
)
def test_concurrent_activation_postgresql():
    engine = create_engine(os.environ["AURA_TEST_DATABASE_URL"], pool_size=20)
    try:
        _run_concurrent_activation(engine)
    finally:
        Base.metadata.drop_all(engine)


def _run_concurrent_activation(engine) -> None:  # noqa: ANN001
    Base.metadata.create_all(engine)
    principal = Principal(DEV_PRINCIPAL_USER_ID, "dev")
    with Session(engine) as s:
        s.add(User(id=DEV_PRINCIPAL_USER_ID, display_name="Dev"))
        ids = [uuid.uuid4() for _ in range(4)]
        for i, vid in enumerate(ids):
            s.add(
                Vehicle(
                    id=vid,
                    owner_id=DEV_PRINCIPAL_USER_ID,
                    display_name=f"Car {i}",
                    fuel_type="GASOLINE",
                    adapter_type="SIMULATOR",
                )
            )
        s.commit()

    errors: list[BaseException] = []
    barrier = threading.Barrier(16)

    def worker(n: int) -> None:
        try:
            barrier.wait()
            with Session(engine, expire_on_commit=False) as s:
                profile_service.activate_vehicle(s, principal, ids[n % len(ids)])
        except BaseException as exc:  # noqa: BLE001 - collected and asserted below
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(n,)) for n in range(16)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    with Session(engine) as s:
        count = s.scalar(select(func.count()).where(Vehicle.is_active))
    assert count == 1
    engine.dispose()


# ----------------------------------------------------------------- dashboard data
def test_dashboard_reads_the_active_vehicle(dev_client):
    a = new_vehicle(dev_client, "Sedan A")
    b = new_vehicle(dev_client, "EV B", fuel="EV")
    dev_client.post(f"{BASE}/{b}/activate")
    active = dev_client.get(f"{BASE}/active").json()["vehicle"]
    assert active["id"] == b and active["display_name"] == "EV B"
    dev_client.post(f"{BASE}/{b}/connect")
    status = dev_client.get(f"{BASE}/{active['id']}/status").json()
    assert status["vehicle"]["display_name"] == "EV B"
    assert status["is_simulated"] is True and status["connection"] == "CONNECTED"
    assert status["fields"]["fuel_level_pct"]["reason"] == "NOT_SUPPORTED"  # EV: no invented fuel
    dev_client.post(f"{BASE}/{a}/activate")
    assert dev_client.get(f"{BASE}/active").json()["vehicle"]["id"] == a


def test_simulator_mode_per_vehicle(dev_client):
    a = new_vehicle(dev_client, "A")
    dev_client.post(f"{BASE}/{a}/connect")
    r = dev_client.post(f"{BASE}/{a}/simulator/mode", json={"mode": "DRIVING"})
    assert r.status_code == 200
    assert r.json()["simulator_mode"] == "DRIVING"
    assert dev_client.post(f"{BASE}/{a}/simulator/mode", json={"mode": "FLY"}).status_code == 422
    assert (
        dev_client.post(
            f"{BASE}/{uuid.uuid4()}/simulator/mode", json={"mode": "PARKED"}
        ).status_code
        == 404
    )


# ----------------------------------------------------------------- deletion policy
def test_vehicle_without_history_can_be_deleted(dev_client):
    a = new_vehicle(dev_client, "A")
    dev_client.post(f"{BASE}/{a}/activate")
    assert dev_client.delete(f"{BASE}/{a}", params={"confirm": "true"}).status_code == 204
    assert dev_client.get(f"{BASE}/active").json() == {"vehicle": None}


@pytest.mark.parametrize("action", ["CLIMATE_ON", "BRAKE"])  # SUCCESS-path / REJECTED
def test_vehicle_with_any_history_is_kept(dev_client, db_engine, action):
    a = new_vehicle(dev_client, "A")
    dev_client.post(f"{BASE}/{a}/connect")
    dev_client.post(f"{BASE}/{a}/actions", json={"action": action})
    with Session(db_engine) as s:
        before = s.scalars(select(VehicleActionHistory)).all()
        snapshot = [(h.id, h.status, h.result) for h in before]
    r = dev_client.delete(f"{BASE}/{a}", params={"confirm": "true"})
    assert r.status_code == 409
    assert "Deactivate it instead" in r.json()["detail"]
    with Session(db_engine) as s:
        after = [(h.id, h.status, h.result) for h in s.scalars(select(VehicleActionHistory))]
    assert after == snapshot
    # The supported way to stop using it:
    dev_client.post(f"{BASE}/{a}/activate")
    assert dev_client.post(f"{BASE}/{a}/deactivate").json()["is_active"] is False
    with Session(db_engine) as s:
        assert len(s.scalars(select(VehicleActionHistory)).all()) == len(snapshot)


def test_failed_history_also_blocks_deletion(dev_client):
    a = new_vehicle(dev_client, "A")  # disconnected -> action FAILED
    assert dev_client.post(f"{BASE}/{a}/actions", json={"action": "CLIMATE_ON"}).status_code == 503
    assert dev_client.delete(f"{BASE}/{a}", params={"confirm": "true"}).status_code == 409
