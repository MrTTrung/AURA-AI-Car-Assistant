"""Task 6: reminders API — validation, ownership, time handling and status rules."""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.auth import Principal, get_current_principal
from app.main import create_app
from app.models import Reminder, User
from tests.conftest import dev_settings

BASE = "/api/reminders"
OTHER_USER = uuid.UUID("44444444-4444-4444-8444-444444444444")


def future(hours: float = 2, tz: str = "+07:00") -> str:
    """ISO 8601 string with an explicit offset, `hours` from now."""
    sign = 1 if tz[0] == "+" else -1
    hh, mm = int(tz[1:3]), int(tz[4:6])
    offset = timedelta(hours=hh, minutes=mm) * sign
    local = datetime.now(UTC) + timedelta(hours=hours) + offset
    return local.replace(tzinfo=None).isoformat(timespec="seconds") + tz


def create(client, **body) -> dict:
    payload = {"title": "Thay dầu", "remind_at": future()} | body
    r = client.post(BASE, json=payload)
    assert r.status_code == 201, r.text
    return r.json()


def new_vehicle(client, name: str = "Xe A") -> str:
    r = client.post("/api/vehicles", json={"display_name": name, "fuel_type": "GASOLINE"})
    assert r.status_code == 201
    return r.json()["id"]


@contextmanager
def as_other_user(app, engine) -> Iterator[None]:
    with Session(engine) as s:
        if s.get(User, OTHER_USER) is None:
            s.add(User(id=OTHER_USER, display_name="Other"))
            s.commit()
    app.dependency_overrides[get_current_principal] = lambda: Principal(OTHER_USER, "dev")
    try:
        yield
    finally:
        app.dependency_overrides.clear()


def force_remind_at(engine, reminder_id: str, when: datetime) -> None:
    """Move a reminder into the past directly in the DB (the API refuses past times)."""
    with Session(engine) as s:
        s.execute(
            update(Reminder).where(Reminder.id == uuid.UUID(reminder_id)).values(remind_at=when)
        )
        s.commit()


# ----------------------------------------------------------------- create
def test_create_reminder(dev_client):
    body = create(
        dev_client,
        title="  Đăng kiểm xe  ",
        description="Mang theo giấy tờ",
        reminder_type="DOCUMENT",
    )
    assert body["title"] == "Đăng kiểm xe"
    assert body["description"] == "Mang theo giấy tờ"
    assert body["reminder_type"] == "DOCUMENT"
    assert body["status"] == "PENDING"
    assert body["completed_at"] is None
    assert body["vehicle_id"] is None
    assert body["is_overdue"] is False
    assert "owner_id" not in body and "user_id" not in body


def test_defaults_and_empty_description(dev_client):
    body = create(dev_client, description="   ")
    assert body["reminder_type"] == "GENERAL"
    assert body["description"] is None


def test_remind_at_is_stored_as_the_same_instant_in_utc(dev_client):
    when = datetime.now(UTC).replace(microsecond=0) + timedelta(days=2)
    local = (when + timedelta(hours=7)).replace(tzinfo=None).isoformat() + "+07:00"
    body = create(dev_client, remind_at=local)
    got = datetime.fromisoformat(body["remind_at"].replace("Z", "+00:00"))
    assert got == when
    assert got.utcoffset() == timedelta(0)
    # Round-trip through GET gives the same instant.
    again = dev_client.get(f"{BASE}/{body['id']}").json()
    assert datetime.fromisoformat(again["remind_at"].replace("Z", "+00:00")) == when


@pytest.mark.parametrize(
    ("patch", "fragment"),
    [
        ({"remind_at": "2030-01-01T08:00:00"}, "timezone"),  # naive -> 422 (owner decision)
        ({"remind_at": "not-a-date"}, "remind_at"),
        ({"remind_at": None}, "remind_at"),
        ({"title": ""}, "title"),
        ({"title": "   "}, "title"),
        ({"title": "x" * 201}, "title"),
        ({"title": 123}, "title"),
        ({"description": "x" * 2001}, "description"),
        ({"reminder_type": "BIRTHDAY"}, "reminder_type"),
        ({"vehicle_id": "not-a-uuid"}, "vehicle_id"),
        ({"owner_id": str(OTHER_USER)}, "owner_id"),
        ({"user_id": str(OTHER_USER)}, "user_id"),
        ({"status": "COMPLETED"}, "status"),
        ({"completed_at": "2030-01-01T08:00:00+07:00"}, "completed_at"),
        ({"id": str(uuid.uuid4())}, "id"),
    ],
)
def test_create_validation(dev_client, patch, fragment):
    payload = {"title": "Nhắc", "remind_at": future()} | patch
    r = dev_client.post(BASE, json=payload)
    assert r.status_code == 422, r.text
    assert fragment in r.text


def test_create_missing_fields_and_bad_body(dev_client):
    assert dev_client.post(BASE, json={"title": "x"}).status_code == 422
    assert dev_client.post(BASE, json={"remind_at": future()}).status_code == 422
    assert dev_client.post(BASE, json=[1, 2]).status_code == 422
    r = dev_client.post(BASE, content=b"{bad json", headers={"Content-Type": "application/json"})
    assert r.status_code == 422


def test_create_rejects_past_and_far_future(dev_client):
    r = dev_client.post(BASE, json={"title": "x", "remind_at": future(hours=-1)})
    assert r.status_code == 422
    assert "past" in r.json()["detail"]
    r = dev_client.post(BASE, json={"title": "x", "remind_at": future(hours=24 * 365 * 11)})
    assert r.status_code == 422
    assert "10 years" in r.json()["detail"]
    # A few seconds in the past ("now" from a slow client) is tolerated.
    assert (
        dev_client.post(BASE, json={"title": "x", "remind_at": future(hours=-0.005)}).status_code
        == 201
    )


def test_other_timezones_are_accepted(dev_client):
    create(dev_client, remind_at=future(tz="-05:00"))
    create(dev_client, remind_at=future(tz="+00:00"))
    r = dev_client.post(BASE, json={"title": "x", "remind_at": future().replace("+07:00", "Z")})
    assert r.status_code == 201


# ----------------------------------------------------------------- vehicle link
def test_link_own_vehicle(dev_client):
    vid = new_vehicle(dev_client)
    assert create(dev_client, vehicle_id=vid, reminder_type="MAINTENANCE")["vehicle_id"] == vid


def test_cannot_link_unknown_or_foreign_vehicle(dev_client, dev_app, db_engine):
    r = dev_client.post(
        BASE, json={"title": "x", "remind_at": future(), "vehicle_id": str(uuid.uuid4())}
    )
    assert r.status_code == 422
    assert r.json()["detail"] == "vehicle_id: vehicle not found"
    mine = new_vehicle(dev_client)
    with as_other_user(dev_app, db_engine):
        r = dev_client.post(BASE, json={"title": "x", "remind_at": future(), "vehicle_id": mine})
        assert r.status_code == 422
        own = create(dev_client)
        r = dev_client.patch(f"{BASE}/{own['id']}", json={"vehicle_id": mine})
        assert r.status_code == 422
        assert dev_client.get(f"{BASE}/{own['id']}").json()["vehicle_id"] is None


def test_deleting_vehicle_unlinks_but_keeps_reminder(dev_client):
    vid = new_vehicle(dev_client)
    rem = create(dev_client, vehicle_id=vid)
    assert dev_client.delete(f"/api/vehicles/{vid}", params={"confirm": "true"}).status_code == 204
    body = dev_client.get(f"{BASE}/{rem['id']}").json()
    assert body["vehicle_id"] is None
    assert body["title"] == rem["title"]


def test_vehicle_deletion_unlinks_even_without_db_foreign_keys(tmp_path):
    """The app's own SQLite engine does not enable FKs: unlinking must not depend on them."""
    from app.database.session import build_engine
    from app.models import Base

    engine = build_engine(f"sqlite:///{(tmp_path / 'nofk.db').as_posix()}")
    Base.metadata.create_all(engine)
    try:
        with TestClient(create_app(dev_settings(), engine=engine)) as c:
            vid = new_vehicle(c)
            rem = create(c, vehicle_id=vid)
            assert c.delete(f"/api/vehicles/{vid}", params={"confirm": "true"}).status_code == 204
            assert c.get(f"{BASE}/{rem['id']}").json()["vehicle_id"] is None
    finally:
        engine.dispose()


def test_patch_can_unlink_vehicle(dev_client):
    vid = new_vehicle(dev_client)
    rem = create(dev_client, vehicle_id=vid)
    r = dev_client.patch(f"{BASE}/{rem['id']}", json={"vehicle_id": None})
    assert r.status_code == 200 and r.json()["vehicle_id"] is None


# ----------------------------------------------------------------- ownership
def test_other_user_cannot_see_or_change_reminders(dev_client, dev_app, db_engine):
    mine = create(dev_client, title="Bí mật")
    with as_other_user(dev_app, db_engine):
        assert dev_client.get(BASE).json()["total"] == 0
        assert dev_client.get(f"{BASE}/{mine['id']}").status_code == 404
        assert dev_client.patch(f"{BASE}/{mine['id']}", json={"title": "hacked"}).status_code == 404
        assert dev_client.post(f"{BASE}/{mine['id']}/complete").status_code == 404
        r = dev_client.delete(f"{BASE}/{mine['id']}", params={"confirm": "true"})
        assert r.status_code == 404
        assert "Bí mật" not in r.text
    after = dev_client.get(f"{BASE}/{mine['id']}").json()
    assert after["title"] == "Bí mật" and after["status"] == "PENDING"


def test_ownership_hints_from_client_are_ignored(dev_client, db_engine):
    r = dev_client.get(BASE, params={"user_id": str(OTHER_USER), "owner_id": str(OTHER_USER)})
    assert r.status_code == 200
    body = create(dev_client)
    with Session(db_engine) as s:
        owner = s.scalar(select(Reminder.owner_id).where(Reminder.id == uuid.UUID(body["id"])))
    assert owner != OTHER_USER


def test_requires_authentication(db_engine):
    app = create_app(dev_settings(dev_principal_enabled=False), engine=db_engine)
    with TestClient(app) as c:
        assert c.get(BASE).status_code == 401
        assert c.post(BASE, json={"title": "x", "remind_at": future()}).status_code == 401


def test_unknown_and_malformed_ids(dev_client):
    assert dev_client.get(f"{BASE}/{uuid.uuid4()}").status_code == 404
    assert dev_client.get(f"{BASE}/nope").status_code == 422
    assert dev_client.post(f"{BASE}/nope/complete").status_code == 422


# ----------------------------------------------------------------- list & filters
def test_list_sorted_by_time_with_filters(dev_client, db_engine):
    vid = new_vehicle(dev_client)
    later = create(dev_client, title="Sau", remind_at=future(hours=48), reminder_type="APPOINTMENT")
    soon = create(dev_client, title="Sắp", remind_at=future(hours=3), vehicle_id=vid)
    late = create(dev_client, title="Trễ", reminder_type="FUEL_CHARGE")
    force_remind_at(db_engine, late["id"], datetime.now(UTC) - timedelta(hours=5))
    done = create(dev_client, title="Xong", remind_at=future(hours=1))
    dev_client.post(f"{BASE}/{done['id']}/complete")

    titles = lambda r: [x["title"] for x in r.json()["items"]]  # noqa: E731
    r = dev_client.get(BASE)
    assert titles(r) == ["Trễ", "Xong", "Sắp", "Sau"]
    assert r.json()["total"] == 4
    overdue = {x["title"]: x["is_overdue"] for x in r.json()["items"]}
    assert overdue == {"Trễ": True, "Xong": False, "Sắp": False, "Sau": False}

    assert titles(dev_client.get(BASE, params={"due": "overdue"})) == ["Trễ"]
    assert titles(dev_client.get(BASE, params={"due": "upcoming"})) == ["Sắp"]
    assert titles(dev_client.get(BASE, params={"status": "COMPLETED"})) == ["Xong"]
    assert titles(dev_client.get(BASE, params={"reminder_type": "APPOINTMENT"})) == ["Sau"]
    assert titles(dev_client.get(BASE, params={"vehicle_id": vid})) == ["Sắp"]
    page = dev_client.get(BASE, params={"limit": 2, "offset": 1}).json()
    assert [x["title"] for x in page["items"]] == ["Xong", "Sắp"] and page["total"] == 4
    assert later["status"] == soon["status"] == "PENDING"


@pytest.mark.parametrize(
    "params",
    [
        {"status": "DONE"},
        {"reminder_type": "X"},
        {"due": "tomorrow"},
        {"limit": 0},
        {"limit": 101},
        {"offset": -1},
        {"vehicle_id": "x"},
    ],
)
def test_list_rejects_invalid_filters(dev_client, params):
    assert dev_client.get(BASE, params=params).status_code == 422


# ----------------------------------------------------------------- update
def test_patch_fields(dev_client):
    rem = create(dev_client)
    new_time = future(hours=30)
    r = dev_client.patch(
        f"{BASE}/{rem['id']}",
        json={
            "title": "Rửa xe",
            "description": "Cuối tuần",
            "reminder_type": "MAINTENANCE",
            "remind_at": new_time,
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert (body["title"], body["description"], body["reminder_type"]) == (
        "Rửa xe",
        "Cuối tuần",
        "MAINTENANCE",
    )
    assert datetime.fromisoformat(
        body["remind_at"].replace("Z", "+00:00")
    ) == datetime.fromisoformat(new_time)


@pytest.mark.parametrize(
    "patch",
    [
        {},
        {"title": None},
        {"remind_at": None},
        {"status": None},
        {"reminder_type": None},
        {"status": "COMPLETED"},
        {"status": "ARCHIVED"},
        {"remind_at": "2030-01-01T08:00:00"},
        {"owner_id": str(OTHER_USER)},
        {"completed_at": "2030-01-01T08:00:00+07:00"},
    ],
)
def test_patch_validation(dev_client, patch):
    rem = create(dev_client)
    assert dev_client.patch(f"{BASE}/{rem['id']}", json=patch).status_code == 422
    assert dev_client.get(f"{BASE}/{rem['id']}").json()["status"] == "PENDING"


def test_patch_rejects_past_time_for_pending(dev_client):
    rem = create(dev_client)
    r = dev_client.patch(f"{BASE}/{rem['id']}", json={"remind_at": future(hours=-2)})
    assert r.status_code == 422


def test_editing_title_of_overdue_reminder_is_allowed(dev_client, db_engine):
    rem = create(dev_client)
    force_remind_at(db_engine, rem["id"], datetime.now(UTC) - timedelta(days=1))
    r = dev_client.patch(f"{BASE}/{rem['id']}", json={"title": "Đã trễ"})
    assert r.status_code == 200 and r.json()["is_overdue"] is True


# ----------------------------------------------------------------- status transitions
def test_complete_and_idempotent(dev_client):
    rem = create(dev_client)
    r = dev_client.post(f"{BASE}/{rem['id']}/complete")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "COMPLETED" and body["completed_at"] is not None
    assert body["is_overdue"] is False
    again = dev_client.post(f"{BASE}/{rem['id']}/complete").json()
    assert again["completed_at"] == body["completed_at"]


def test_cancel_reopen_and_complete_rules(dev_client):
    rem = create(dev_client)
    r = dev_client.patch(f"{BASE}/{rem['id']}", json={"status": "CANCELLED"})
    assert r.status_code == 200 and r.json()["status"] == "CANCELLED"
    r = dev_client.post(f"{BASE}/{rem['id']}/complete")
    assert r.status_code == 409
    assert "reopen" in r.json()["detail"]
    assert (
        dev_client.patch(f"{BASE}/{rem['id']}", json={"status": "PENDING"}).json()["status"]
        == "PENDING"
    )
    assert dev_client.post(f"{BASE}/{rem['id']}/complete").json()["status"] == "COMPLETED"
    # Reopening a completed reminder clears completed_at (DB CHECK keeps this consistent).
    reopened = dev_client.patch(f"{BASE}/{rem['id']}", json={"status": "PENDING"}).json()
    assert reopened["status"] == "PENDING" and reopened["completed_at"] is None


# ----------------------------------------------------------------- delete
def test_delete_requires_confirmation(dev_client):
    rem = create(dev_client)
    assert dev_client.delete(f"{BASE}/{rem['id']}").status_code == 400
    assert dev_client.get(f"{BASE}/{rem['id']}").status_code == 200
    assert dev_client.delete(f"{BASE}/{rem['id']}", params={"confirm": "true"}).status_code == 204
    assert dev_client.get(f"{BASE}/{rem['id']}").status_code == 404
    assert dev_client.delete(f"{BASE}/{rem['id']}", params={"confirm": "true"}).status_code == 404
