"""Task 4: simulated vehicle control, SafetyPolicy and action history."""

import logging
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import event, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.adapters.vehicle.base import AdapterCommandError, ComfortState
from app.core.auth import Principal, get_current_principal
from app.models import ActionStatus, User, VehicleActionHistory
from app.modules.vehicle import action_service

BASE = "/api/vehicles"
OTHER_USER = uuid.UUID("22222222-2222-4222-8222-222222222222")


# ----------------------------------------------------------------- helpers
@pytest.fixture
def car(dev_client) -> str:
    """A connected SIMULATOR vehicle owned by the dev principal."""
    r = dev_client.post(BASE, json={"display_name": "Test car", "fuel_type": "GASOLINE"})
    assert r.status_code == 201
    vid = r.json()["id"]
    assert dev_client.post(f"{BASE}/{vid}/connect").json()["connection_status"] == "CONNECTED"
    return vid


def act(client, vid: str, action: str, **parameters):
    return client.post(f"{BASE}/{vid}/actions", json={"action": action, "parameters": parameters})


def rows(engine) -> list[VehicleActionHistory]:
    with Session(engine) as s:
        return list(
            s.scalars(select(VehicleActionHistory).order_by(VehicleActionHistory.created_at))
        )


def comfort(client, vid: str) -> dict:
    fields = client.get(f"{BASE}/{vid}/status").json()["fields"]
    return {
        k: fields[k]["value"]
        for k in ("climate_power", "climate_target_c", "media_volume", "media_muted")
    }


def sim(dev_app, vid: str):
    s = dev_app.state.simulators.peek(uuid.UUID(vid))
    assert s is not None
    return s


# ----------------------------------------------------------------- success paths
def test_climate_on_off_records_success(dev_client, car, db_engine):
    r = act(dev_client, car, "CLIMATE_ON")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "SUCCESS"
    assert body["adapter_type"] == "SIMULATOR"
    assert body["result"]["state"]["climate_power"] is True
    assert body["completed_at"] is not None
    assert body["correlation_id"] == r.headers["X-Correlation-ID"]
    assert comfort(dev_client, car)["climate_power"] is True

    assert act(dev_client, car, "CLIMATE_OFF").json()["result"]["state"]["climate_power"] is False
    assert comfort(dev_client, car)["climate_power"] is False
    assert [(h.action, h.status) for h in rows(db_engine)] == [
        ("CLIMATE_ON", ActionStatus.SUCCESS),
        ("CLIMATE_OFF", ActionStatus.SUCCESS),
    ]


@pytest.mark.parametrize("temp", [16, 22.5, 30])
def test_set_temperature_valid(dev_client, car, temp):
    r = act(dev_client, car, "CLIMATE_SET_TEMPERATURE", temperature_c=temp)
    assert r.status_code == 201, r.text
    assert r.json()["parameters"] == {"temperature_c": temp}
    assert comfort(dev_client, car)["climate_target_c"] == temp


@pytest.mark.parametrize("volume", [0, 100])
def test_volume_bounds_valid(dev_client, car, volume):
    r = act(dev_client, car, "MEDIA_SET_VOLUME", volume=volume)
    assert r.status_code == 201
    assert comfort(dev_client, car)["media_volume"] == volume


def test_volume_up_down_mute_unmute(dev_client, car):
    assert act(dev_client, car, "MEDIA_VOLUME_UP").json()["result"]["state"]["media_volume"] == 15
    assert act(dev_client, car, "MEDIA_VOLUME_DOWN", step=10).status_code == 201
    assert comfort(dev_client, car)["media_volume"] == 5
    assert act(dev_client, car, "MEDIA_MUTE").status_code == 201
    assert comfort(dev_client, car)["media_muted"] is True
    assert act(dev_client, car, "MEDIA_UNMUTE").status_code == 201
    assert comfort(dev_client, car)["media_muted"] is False


def test_get_climate_status_is_read_only(dev_client, car):
    before = comfort(dev_client, car)
    r = act(dev_client, car, "CLIMATE_GET_STATUS")
    assert r.status_code == 201
    assert r.json()["result"]["state"]["climate_target_c"] == before["climate_target_c"]
    assert comfort(dev_client, car) == before


# ----------------------------------------------------------------- policy rejections
@pytest.mark.parametrize(
    ("action", "params", "reason"),
    [
        ("CLIMATE_SET_TEMPERATURE", {"temperature_c": 15.5}, "OUT_OF_RANGE"),
        ("CLIMATE_SET_TEMPERATURE", {"temperature_c": 30.5}, "OUT_OF_RANGE"),
        ("CLIMATE_SET_TEMPERATURE", {"temperature_c": -40}, "OUT_OF_RANGE"),
        ("CLIMATE_SET_TEMPERATURE", {"temperature_c": 22.3}, "OUT_OF_RANGE"),
        ("CLIMATE_SET_TEMPERATURE", {"temperature_c": "22"}, "INVALID_PARAMETER_TYPE"),
        ("CLIMATE_SET_TEMPERATURE", {"temperature_c": True}, "INVALID_PARAMETER_TYPE"),
        ("CLIMATE_SET_TEMPERATURE", {"temperature_c": None}, "INVALID_PARAMETER_TYPE"),
        ("CLIMATE_SET_TEMPERATURE", {}, "MISSING_PARAMETER"),
        ("MEDIA_SET_VOLUME", {"volume": 101}, "OUT_OF_RANGE"),
        ("MEDIA_SET_VOLUME", {"volume": -1}, "OUT_OF_RANGE"),
        ("MEDIA_SET_VOLUME", {"volume": 50.5}, "INVALID_PARAMETER_TYPE"),
        ("MEDIA_SET_VOLUME", {"volume": "50"}, "INVALID_PARAMETER_TYPE"),
        ("MEDIA_SET_VOLUME", {"volume": [50]}, "INVALID_PARAMETER_TYPE"),
        ("MEDIA_VOLUME_UP", {"step": 0}, "OUT_OF_RANGE"),
        ("MEDIA_VOLUME_UP", {"step": 21}, "OUT_OF_RANGE"),
        ("CLIMATE_ON", {"temperature_c": 22}, "UNKNOWN_PARAMETER"),
        ("OPEN_TRUNK", {}, "ACTION_NOT_ALLOWED"),
        ("UNLOCK_DOORS", {}, "ACTION_NOT_ALLOWED"),
        ("BRAKE", {}, "SAFETY_CRITICAL_FORBIDDEN"),
        ("APPLY_BRAKE", {"force": 100}, "SAFETY_CRITICAL_FORBIDDEN"),
        ("SET_THROTTLE", {"pct": 50}, "SAFETY_CRITICAL_FORBIDDEN"),
        ("STEERING_ANGLE", {"deg": 10}, "SAFETY_CRITICAL_FORBIDDEN"),
        ("ENGINE_STOP", {}, "SAFETY_CRITICAL_FORBIDDEN"),
        ("DISABLE_AIRBAG", {}, "SAFETY_CRITICAL_FORBIDDEN"),
    ],
)
def test_policy_rejections_are_recorded(dev_client, car, db_engine, action, params, reason):
    before = comfort(dev_client, car)
    r = act(dev_client, car, action, **params)
    assert r.status_code == 422, r.text
    body = r.json()
    assert body["action"]["status"] == "REJECTED"
    assert body["action"]["result"]["reason_code"] == reason
    assert body["detail"] == body["action"]["result"]["message"]
    assert comfort(dev_client, car) == before  # nothing changed, nothing clamped
    [record] = rows(db_engine)
    assert record.status is ActionStatus.REJECTED and record.completed_at is not None


@pytest.mark.parametrize("literal", ["NaN", "Infinity", "-Infinity"])
def test_non_finite_numbers_rejected(dev_client, car, db_engine, literal):
    raw = '{"action": "CLIMATE_SET_TEMPERATURE", "parameters": {"temperature_c": LIT}}'.replace(
        "LIT", literal
    )
    r = dev_client.post(
        f"{BASE}/{car}/actions", content=raw, headers={"Content-Type": "application/json"}
    )
    assert r.status_code == 422
    # Reaches the SafetyPolicy: recorded as REJECTED; the raw value is not stored
    # (PostgreSQL JSONB cannot even hold NaN/Infinity).
    action = r.json()["action"]
    assert action["status"] == "REJECTED"
    assert action["result"]["reason_code"] == "INVALID_PARAMETER_TYPE"
    assert action["parameters"] == {"temperature_c": "<non-finite>"}
    assert [x.status for x in rows(db_engine)] == [ActionStatus.REJECTED]
    assert comfort(dev_client, car)["climate_target_c"] == 24.0


def test_volume_step_beyond_limit_is_rejected_not_clamped(dev_client, car):
    assert act(dev_client, car, "MEDIA_SET_VOLUME", volume=98).status_code == 201
    r = act(dev_client, car, "MEDIA_VOLUME_UP", step=5)
    assert r.status_code == 422
    assert r.json()["action"]["result"]["reason_code"] == "OUT_OF_RANGE"
    assert comfort(dev_client, car)["media_volume"] == 98
    assert act(dev_client, car, "MEDIA_VOLUME_UP", step=2).status_code == 201
    assert comfort(dev_client, car)["media_volume"] == 100


@pytest.mark.parametrize(
    "body",
    [
        {"action": "climate_on"},  # schema: uppercase names only
        {"action": ""},
        {"action": "X" * 65},
        {"parameters": {}},
        {"action": "CLIMATE_ON", "parameters": [1, 2]},
        {"action": "CLIMATE_ON", "parameters": {f"k{i}": i for i in range(11)}},
    ],
)
def test_malformed_requests_are_422_and_not_recorded(dev_client, car, db_engine, body):
    assert dev_client.post(f"{BASE}/{car}/actions", json=body).status_code == 422
    assert rows(db_engine) == []


# ----------------------------------------------------------------- spoofing / ownership
@pytest.mark.parametrize(
    "extra",
    [
        {"user_id": str(OTHER_USER)},
        {"owner_id": str(OTHER_USER)},
        {"status": "SUCCESS"},
        {"result": {"state": {"climate_power": True}}},
        {"adapter_type": "OBD2"},
        {"completed_at": "2026-01-01T00:00:00Z"},
    ],
)
def test_server_managed_fields_cannot_be_spoofed(dev_client, car, db_engine, extra):
    r = dev_client.post(f"{BASE}/{car}/actions", json={"action": "CLIMATE_ON"} | extra)
    assert r.status_code == 422
    assert rows(db_engine) == []
    assert comfort(dev_client, car)["climate_power"] is False


def test_user_id_hints_are_ignored(dev_client, car, db_engine):
    r = dev_client.post(
        f"{BASE}/{car}/actions",
        json={"action": "CLIMATE_ON"},
        params={"user_id": str(OTHER_USER)},
        headers={"X-User-Id": str(OTHER_USER)},
    )
    assert r.status_code == 201
    [record] = rows(db_engine)
    assert record.user_id != OTHER_USER


def test_other_principal_cannot_control_or_read(dev_client, dev_app, car, db_engine):
    assert act(dev_client, car, "CLIMATE_ON").status_code == 201
    [mine] = rows(db_engine)
    with Session(db_engine) as s:
        s.add(User(id=OTHER_USER, display_name="Other"))
        s.commit()
    dev_app.dependency_overrides[get_current_principal] = lambda: Principal(OTHER_USER, "dev")
    try:
        for r in (
            act(dev_client, car, "CLIMATE_OFF"),
            act(dev_client, car, "BRAKE"),  # no REJECTED record leaks onto someone else's car
            dev_client.get(f"{BASE}/{car}/actions"),
            dev_client.get(f"{BASE}/{car}/actions/{mine.id}"),
            dev_client.get(f"{BASE}/{car}/status"),
            dev_client.post(f"{BASE}/{car}/disconnect"),
        ):
            assert r.status_code == 404
            assert "SUCCESS" not in r.text
    finally:
        dev_app.dependency_overrides.clear()
    assert len(rows(db_engine)) == 1
    assert comfort(dev_client, car)["climate_power"] is True


def test_unknown_vehicle_and_action_ids(dev_client, car):
    missing = uuid.uuid4()
    assert act(dev_client, str(missing), "CLIMATE_ON").status_code == 404
    assert dev_client.get(f"{BASE}/{missing}/actions").status_code == 404
    assert dev_client.get(f"{BASE}/{car}/actions/{uuid.uuid4()}").status_code == 404
    assert dev_client.get(f"{BASE}/{car}/actions/not-a-uuid").status_code == 422
    assert dev_client.get(f"{BASE}/not-a-uuid/status").status_code == 422


# ----------------------------------------------------------------- adapter failures
def test_new_vehicle_starts_disconnected_and_action_fails(dev_client, db_engine):
    vid = dev_client.post(BASE, json={"display_name": "Fresh", "fuel_type": "EV"}).json()["id"]
    status_body = dev_client.get(f"{BASE}/{vid}/status").json()
    assert status_body["connection"] == "DISCONNECTED"
    assert all(f["value"] is None for f in status_body["fields"].values())

    r = act(dev_client, vid, "CLIMATE_ON")
    assert r.status_code == 503
    assert r.json()["action"]["status"] == "FAILED"
    assert r.json()["action"]["result"]["reason_code"] == "ADAPTER_UNAVAILABLE"
    [record] = rows(db_engine)
    assert record.status is ActionStatus.FAILED


def test_disconnect_mid_session(dev_client, car):
    assert act(dev_client, car, "CLIMATE_ON").status_code == 201
    assert dev_client.post(f"{BASE}/{car}/disconnect").json()["connection_status"] == "DISCONNECTED"
    r = act(dev_client, car, "CLIMATE_OFF")
    assert r.status_code == 503
    assert r.json()["action"]["status"] == "FAILED"
    # No stale value presented as current: status is unavailable, not "off".
    fields = dev_client.get(f"{BASE}/{car}/status").json()["fields"]
    assert fields["climate_power"]["available"] is False
    assert fields["climate_power"]["value"] is None
    dev_client.post(f"{BASE}/{car}/connect")
    assert comfort(dev_client, car)["climate_power"] is True  # the failed OFF did not apply


def test_simulator_fault(dev_client, dev_app, car):
    sim(dev_app, car).inject_fault()
    r = act(dev_client, car, "MEDIA_MUTE")
    assert r.status_code == 503
    assert r.json()["action"]["result"]["reason_code"] == "ADAPTER_UNAVAILABLE"
    assert dev_client.get(f"{BASE}/{car}/status").json()["connection"] == "ERROR"


def test_simulator_command_error(dev_client, dev_app, car, monkeypatch):
    def boom(_change):
        raise AdapterCommandError("simulated actuator failure")

    monkeypatch.setattr(sim(dev_app, car), "apply_comfort", boom)
    r = act(dev_client, car, "CLIMATE_ON")
    assert r.status_code == 503
    assert r.json()["action"]["status"] == "FAILED"
    assert r.json()["action"]["result"]["reason_code"] == "ADAPTER_COMMAND_FAILED"


def test_unconfirmed_change_is_not_success(dev_client, dev_app, car, monkeypatch):
    # Adapter "succeeds" but reads back a state that does not match the request.
    monkeypatch.setattr(
        sim(dev_app, car),
        "apply_comfort",
        lambda _c: ComfortState(
            climate_power=False, climate_target_c=24.0, media_volume=10, media_muted=False
        ),
    )
    r = act(dev_client, car, "CLIMATE_ON")
    assert r.status_code == 503
    assert r.json()["action"]["result"]["reason_code"] == "VERIFICATION_FAILED"


def test_unexpected_error_is_failed_and_generic(dev_client, dev_app, car, monkeypatch, caplog):
    def boom(_change):
        raise RuntimeError("internal detail password=hunter2")

    monkeypatch.setattr(sim(dev_app, car), "apply_comfort", boom)
    with caplog.at_level(logging.INFO):
        r = act(dev_client, car, "CLIMATE_ON")
    assert r.status_code == 500
    assert r.json()["action"]["result"]["reason_code"] == "INTERNAL_ERROR"
    assert "hunter2" not in r.text


# ----------------------------------------------------------------- database failures
def test_database_down_before_recording(dev_client, car, db_engine):
    def fail(session, _ctx, _instances):
        if any(isinstance(o, VehicleActionHistory) for o in session.new):
            raise OperationalError("INSERT", {}, Exception("db down: secret_pw"))

    event.listen(Session, "before_flush", fail)
    try:
        r = act(dev_client, car, "CLIMATE_ON")
    finally:
        event.remove(Session, "before_flush", fail)
    assert r.status_code == 503
    assert r.json()["detail"] == "Database unavailable"
    assert "secret_pw" not in r.text
    assert rows(db_engine) == []
    assert comfort(dev_client, car)["climate_power"] is False  # nothing executed


def test_database_down_when_recording_success(dev_client, car, db_engine, monkeypatch):
    real_finish = action_service._finish

    def flaky_finish(session, record, st, result):
        if st is ActionStatus.SUCCESS:
            raise OperationalError("UPDATE", {}, Exception("db down"))
        return real_finish(session, record, st, result)

    monkeypatch.setattr(action_service, "_finish", flaky_finish)
    r = act(dev_client, car, "CLIMATE_ON")
    assert r.status_code == 503
    # Simulator change was compensated: no unrecorded change stays applied.
    assert comfort(dev_client, car)["climate_power"] is False
    [record] = rows(db_engine)
    assert record.status is ActionStatus.PENDING  # left for reconciliation


def test_stale_pending_is_detected_and_reconciled(dev_client, car, db_engine):
    # A fresh PENDING (in flight) is left alone; an old one becomes FAILED.
    now = datetime.now(UTC)
    with Session(db_engine) as s:
        user_id = s.scalars(select(User.id)).first()
        for created, cid in ((now, "fresh-0001"), (now - timedelta(minutes=5), "stale-0001")):
            s.add(
                VehicleActionHistory(
                    vehicle_id=uuid.UUID(car),
                    user_id=user_id,
                    action="CLIMATE_ON",
                    parameters={},
                    adapter_type="SIMULATOR",
                    status=ActionStatus.PENDING,
                    correlation_id=cid,
                    created_at=created,
                )
            )
        s.commit()
    items = {
        i["correlation_id"]: i for i in dev_client.get(f"{BASE}/{car}/actions").json()["items"]
    }
    assert items["fresh-0001"]["status"] == "PENDING"
    assert items["stale-0001"]["status"] == "FAILED"
    assert items["stale-0001"]["result"]["reason_code"] == "STALE_PENDING"
    # Vehicle with an in-flight action cannot be deleted.
    assert dev_client.delete(f"{BASE}/{car}", params={"confirm": "true"}).status_code == 409


# ----------------------------------------------------------------- history API
def test_history_pagination_order_and_filters(dev_client, car):
    act(dev_client, car, "CLIMATE_ON")
    act(dev_client, car, "BRAKE")
    act(dev_client, car, "MEDIA_SET_VOLUME", volume=40)
    body = dev_client.get(f"{BASE}/{car}/actions").json()
    assert body["total"] == 3
    assert [i["action"] for i in body["items"]] == ["MEDIA_SET_VOLUME", "BRAKE", "CLIMATE_ON"]

    page = dev_client.get(f"{BASE}/{car}/actions", params={"limit": 1, "offset": 1}).json()
    assert [i["action"] for i in page["items"]] == ["BRAKE"]

    rejected = dev_client.get(f"{BASE}/{car}/actions", params={"status": "REJECTED"}).json()
    assert [i["action"] for i in rejected["items"]] == ["BRAKE"]

    future = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    assert dev_client.get(f"{BASE}/{car}/actions", params={"since": future}).json()["total"] == 0
    assert dev_client.get(f"{BASE}/{car}/actions", params={"until": future}).json()["total"] == 3

    one = body["items"][0]
    detail = dev_client.get(f"{BASE}/{car}/actions/{one['id']}").json()
    assert detail == one
    assert detail["created_at"].endswith("Z") or detail["created_at"].endswith("+00:00")


@pytest.mark.parametrize(
    "params",
    [{"limit": 0}, {"limit": 101}, {"offset": -1}, {"status": "DONE"}, {"since": "yesterday"}],
)
def test_history_query_validation(dev_client, car, params):
    assert dev_client.get(f"{BASE}/{car}/actions", params=params).status_code == 422


def test_action_of_another_vehicle_is_404(dev_client, car):
    other = dev_client.post(BASE, json={"display_name": "Second", "fuel_type": "DIESEL"}).json()
    action_id = act(dev_client, car, "CLIMATE_ON").json()["id"]
    assert dev_client.get(f"{BASE}/{other['id']}/actions/{action_id}").status_code == 404


# ----------------------------------------------------------------- privacy
def test_secrets_never_stored_returned_or_logged(dev_client, car, db_engine, caplog):
    with caplog.at_level(logging.DEBUG):
        r1 = act(
            dev_client, car, "CLIMATE_SET_TEMPERATURE", temperature_c=22, api_key="sk-live-SECRET1"
        )
        r2 = act(dev_client, car, "CLIMATE_SET_TEMPERATURE", temperature_c="token SECRET2")
    for r in (r1, r2):
        assert r.status_code == 422
        assert "SECRET" not in r.text
    assert r1.json()["action"]["parameters"] == {"temperature_c": 22, "_unknown_parameters": 1}
    assert r2.json()["action"]["parameters"] == {"temperature_c": "<str>"}
    for record in rows(db_engine):
        assert "SECRET" not in repr(record.parameters) + repr(record.result)
    assert "SECRET" not in caplog.text
    history = dev_client.get(f"{BASE}/{car}/actions").text
    assert "SECRET" not in history


# ----------------------------------------------------------------- status & lifecycle
def test_vehicle_status_is_labelled_and_profile_aware(dev_client):
    ev = dev_client.post(BASE, json={"display_name": "My EV", "fuel_type": "EV"}).json()
    dev_client.post(f"{BASE}/{ev['id']}/connect")
    body = dev_client.get(f"{BASE}/{ev['id']}/status").json()
    assert body["is_simulated"] is True and body["data_source"] == "SIMULATOR"
    assert body["vehicle"]["display_name"] == "My EV"
    # The simulator does not model EV energy: no invented numbers.
    for key in ("fuel_level_pct", "engine_rpm", "engine_temp_c", "ev_battery_pct"):
        assert body["fields"][key]["value"] is None
        assert body["fields"][key]["reason"] == "NOT_SUPPORTED"
    assert body["fields"]["climate_power"]["available"] is True


def test_vehicle_with_history_cannot_be_deleted(dev_client, dev_app, car, db_engine):
    """Owner decision (Task 5): history is kept; such a vehicle is never physically deleted."""
    act(dev_client, car, "CLIMATE_ON")
    act(dev_client, car, "BRAKE")
    act(dev_client, car, "MEDIA_MUTE")
    before = [(h.id, h.status, h.result, h.completed_at) for h in rows(db_engine)]
    r = dev_client.delete(f"{BASE}/{car}", params={"confirm": "true"})
    assert r.status_code == 409
    assert "deactivate" in r.json()["detail"].lower()
    assert dev_client.get(f"{BASE}/{car}").status_code == 200
    assert [(h.id, h.status, h.result, h.completed_at) for h in rows(db_engine)] == before
    assert dev_app.state.simulators.peek(uuid.UUID(car)) is not None
