import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import Principal, get_current_principal
from app.core.config import DEV_PRINCIPAL_USER_ID
from app.models import User, Vehicle

BASE = "/api/vehicles"

SEDAN = {
    "display_name": "  Xe gia đình  ",
    "make": "Toyota",
    "model": "Vios",
    "year": 2022,
    "fuel_type": "GASOLINE",
    "tank_capacity_l": 42.5,
}

OTHER_USER = uuid.UUID("11111111-1111-4111-8111-111111111111")


def create(client: TestClient, **overrides: object) -> dict:
    r = client.post(BASE, json=SEDAN | overrides)
    assert r.status_code == 201, r.text
    return r.json()


# ---------------------------------------------------------------- happy path
def test_create_vehicle(dev_client):
    body = create(dev_client)
    uuid.UUID(body["id"])
    assert body["display_name"] == "Xe gia đình"  # stripped
    assert body["fuel_type"] == "GASOLINE"
    assert body["tank_capacity_l"] == 42.5
    assert body["battery_capacity_kwh"] is None
    assert body["adapter_type"] == "SIMULATOR"
    assert body["connection_status"] == "DISCONNECTED"
    assert body["is_active"] is False
    assert "owner_id" not in body


def test_create_persists_owner_from_principal(dev_client, db_engine):
    body = create(dev_client)
    with Session(db_engine) as s:
        v = s.get(Vehicle, uuid.UUID(body["id"]))
        assert v is not None and v.owner_id == DEV_PRINCIPAL_USER_ID
        assert s.get(User, DEV_PRINCIPAL_USER_ID) is not None


def test_list_vehicles_with_pagination(dev_client):
    ids = {create(dev_client, display_name=f"Car {i}")["id"] for i in range(3)}
    r = dev_client.get(BASE)
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 3
    assert {v["id"] for v in body["items"]} == ids

    page = dev_client.get(BASE, params={"limit": 2, "offset": 2}).json()
    assert page["total"] == 3 and page["limit"] == 2 and page["offset"] == 2
    assert len(page["items"]) == 1


def test_list_rejects_bad_pagination(dev_client):
    assert dev_client.get(BASE, params={"limit": 0}).status_code == 422
    assert dev_client.get(BASE, params={"limit": 101}).status_code == 422
    assert dev_client.get(BASE, params={"offset": -1}).status_code == 422


def test_get_vehicle(dev_client):
    created = create(dev_client)
    r = dev_client.get(f"{BASE}/{created['id']}")
    assert r.status_code == 200
    assert r.json() == created


def test_update_vehicle(dev_client):
    created = create(dev_client)
    r = dev_client.patch(
        f"{BASE}/{created['id']}", json={"display_name": "Xe đi làm", "year": 2023, "make": None}
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["display_name"] == "Xe đi làm"
    assert body["year"] == 2023
    assert body["make"] is None  # explicit null clears optional field
    assert body["model"] == "Vios"  # untouched


def test_update_fuel_type_consistency(dev_client):
    created = create(dev_client)  # gasoline with a tank
    r = dev_client.patch(f"{BASE}/{created['id']}", json={"fuel_type": "EV"})
    assert r.status_code == 422
    assert "tank_capacity_l" in r.json()["detail"]
    r = dev_client.patch(
        f"{BASE}/{created['id']}",
        json={"fuel_type": "EV", "tank_capacity_l": None, "battery_capacity_kwh": 60},
    )
    assert r.status_code == 200
    assert r.json()["battery_capacity_kwh"] == 60.0


def test_delete_vehicle_requires_confirmation(dev_client):
    created = create(dev_client)
    url = f"{BASE}/{created['id']}"
    r = dev_client.delete(url)
    assert r.status_code == 400
    assert dev_client.get(url).status_code == 200  # still there

    r = dev_client.delete(url, params={"confirm": "true"})
    assert r.status_code == 204
    assert r.content == b""
    assert dev_client.get(url).status_code == 404
    assert dev_client.delete(url, params={"confirm": "true"}).status_code == 404


# ---------------------------------------------------------------- validation
@pytest.mark.parametrize(
    "payload",
    [
        {},  # missing everything
        {"fuel_type": "GASOLINE"},  # missing display_name
        SEDAN | {"display_name": "   "},  # blank after strip
        SEDAN | {"display_name": "x" * 101},
        SEDAN | {"make": "x" * 61},
        SEDAN | {"year": 1800},
        SEDAN | {"year": 2101},
        SEDAN | {"year": "two thousand"},
        SEDAN | {"fuel_type": "ROCKET"},
        SEDAN | {"tank_capacity_l": 0},
        SEDAN | {"tank_capacity_l": -5},
        SEDAN | {"tank_capacity_l": 12345.6},  # exceeds numeric(6,2)
        SEDAN | {"tank_capacity_l": 1.234},  # > 2 decimals
        SEDAN | {"adapter_type": "OBD2"},  # Phase A: simulator only
        SEDAN | {"adapter_type": "TELEPORT"},
        SEDAN | {"battery_capacity_kwh": 50},  # gasoline car with a battery
        {"display_name": "EV", "fuel_type": "EV", "tank_capacity_l": 40},
        SEDAN | {"connection_status": "CONNECTED"},  # server-controlled
        SEDAN | {"is_active": True},  # not part of create
        SEDAN | {"id": str(uuid.uuid4())},
    ],
)
def test_create_rejects_invalid_input(dev_client, payload):
    r = dev_client.post(BASE, json=payload)
    assert r.status_code == 422, r.text
    assert dev_client.get(BASE).json()["total"] == 0


@pytest.mark.parametrize(
    "payload",
    [
        {},  # nothing to update
        {"display_name": None},
        {"fuel_type": None},
        {"adapter_type": None},
        {"year": 3000},
        {"unknown": 1},
    ],
)
def test_update_rejects_invalid_input(dev_client, payload):
    created = create(dev_client)
    r = dev_client.patch(f"{BASE}/{created['id']}", json=payload)
    assert r.status_code == 422, r.text
    assert dev_client.get(f"{BASE}/{created['id']}").json() == created


def test_malformed_uuid_is_422(dev_client):
    assert dev_client.get(f"{BASE}/not-a-uuid").status_code == 422
    assert dev_client.patch(f"{BASE}/123", json={"year": 2020}).status_code == 422
    assert dev_client.delete(f"{BASE}/123", params={"confirm": "true"}).status_code == 422


def test_unknown_uuid_is_404(dev_client):
    missing = f"{BASE}/{uuid.uuid4()}"
    for r in (
        dev_client.get(missing),
        dev_client.patch(missing, json={"year": 2020}),
        dev_client.delete(missing, params={"confirm": "true"}),
    ):
        assert r.status_code == 404
        assert r.json()["detail"] == "Vehicle not found"
        assert "correlation_id" in r.json()


# ---------------------------------------------------------------- ownership
def test_other_principal_cannot_access_vehicle(dev_client, dev_app, db_engine):
    mine = create(dev_client)
    url = f"{BASE}/{mine['id']}"

    with Session(db_engine) as s:
        s.add(User(id=OTHER_USER, display_name="Someone else"))
        s.commit()
    dev_app.dependency_overrides[get_current_principal] = lambda: Principal(
        user_id=OTHER_USER, auth_method="dev"
    )
    try:
        # Indistinguishable from "does not exist": no existence leak.
        assert dev_client.get(url).status_code == 404
        assert dev_client.patch(url, json={"display_name": "Stolen"}).status_code == 404
        assert dev_client.delete(url, params={"confirm": "true"}).status_code == 404
        assert dev_client.get(BASE).json() == {"items": [], "total": 0, "limit": 20, "offset": 0}
        theirs = create(dev_client, display_name="Their car")
    finally:
        dev_app.dependency_overrides.clear()

    # Back as the dev principal: own car untouched, cannot see the other car.
    assert dev_client.get(url).json() == mine
    assert dev_client.get(f"{BASE}/{theirs['id']}").status_code == 404
    assert [v["id"] for v in dev_client.get(BASE).json()["items"]] == [mine["id"]]


def test_client_cannot_spoof_owner(dev_client, db_engine):
    # Ownership fields in the body are rejected outright.
    for field in ("owner_id", "user_id"):
        r = dev_client.post(BASE, json=SEDAN | {field: str(OTHER_USER)})
        assert r.status_code == 422
    created = create(dev_client)
    r = dev_client.patch(f"{BASE}/{created['id']}", json={"owner_id": str(OTHER_USER)})
    assert r.status_code == 422

    # Ownership hints in headers / query string are ignored.
    r = dev_client.post(
        BASE,
        json=SEDAN,
        params={"user_id": str(OTHER_USER)},
        headers={"X-User-Id": str(OTHER_USER)},
    )
    assert r.status_code == 201
    with Session(db_engine) as s:
        owners = set(s.scalars(select(Vehicle.owner_id)))
    assert owners == {DEV_PRINCIPAL_USER_ID}
