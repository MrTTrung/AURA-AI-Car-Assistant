"""P2-01: a recognised emergency is answered while the database is down.

"Database offline" is real here, never a real AURA database:
* ``unconfigured``: no database URL (``session_factory is None``);
* ``unreachable``: a PostgreSQL URL on 127.0.0.1 port 1, where nothing listens, so every
  connection attempt is refused by the OS.
The local model is a fake that records calls (no Ollama).
"""

from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event

from app.adapters.vehicle.base import AdapterType
from app.ai.emergency import EmergencySituation, emergency_reply
from app.core.auth import authenticate_request, provision_principal
from app.core.config import DEV_PRINCIPAL_DISPLAY_NAME, DEV_PRINCIPAL_USER_ID, Settings
from app.database.session import DatabaseUnavailableError
from app.models import FuelType, Reminder, ReminderType, User, Vehicle
from app.modules.assistant.router import get_assistant_service
from tests.conftest import dev_settings
from tests.test_assistant_api import URL, CountingService, FakeChatClient, _row_counts, j

S = EmergencySituation
UNREACHABLE_PG = "postgresql+pg8000://p2_01_offline:p2_01_pw@127.0.0.1:1/p2_01_offline"

EMERGENCIES = [
    # (command, situation, reply language): accented, unaccented, English
    ("Xe bị mất phanh khi đang chạy thì phải làm gì?", S.BRAKE_FAILURE, "vi"),
    ("Ô tô bị cháy rồi", S.FIRE_SMOKE, "vi"),
    ("Tôi bị tai nạn rồi", S.ACCIDENT, "vi"),
    ("Cứu tôi với!", S.GENERIC, "vi"),
    ("phanh bi hong roi", S.BRAKE_FAILURE, "vi"),
    ("xe toi boc khoi", S.FIRE_SMOKE, "vi"),
    ("lop truoc bi no", S.TIRE_BLOWOUT, "vi"),
    ("bi ngo doc khi co", S.CO_EXPOSURE, "vi"),
    ("The brakes are not working!", S.BRAKE_FAILURE, "en"),
    ("My car is on fire", S.FIRE_SMOKE, "en"),
    ("I was rear ended", S.ACCIDENT, "en"),
    ("I need help", S.GENERIC, "en"),
]

# Emergency-like wording that is NOT an emergency: normal path, so database required.
LOOKALIKES = [
    "Làm sao để tránh mất phanh khi đổ đèo?",
    "Phanh ABS là gì?",
    "Bình chữa cháy trên ô tô nên để ở đâu?",
    "xe dang chay thi co nen bat den pha khong",
    "Tìm trạm cứu hộ gần nhất",
    "Bật đèn khẩn cấp",
    "How to avoid a car accident at night",
    "Help me find a gas station",
]

VEHICLE_CONTROL = [
    "Bật điều hòa 22 độ",
    "Tăng âm lượng lên 30",
    "Turn on the AC",
    "Đạp phanh",  # Level 4: refused by the guard when the database is up
    "Tắt động cơ",
]

NORMAL = ["Xin chào", "Thời tiết hôm nay thế nào?", "Nhắc tôi đổ xăng lúc 8 giờ"]


class DbProbe:
    """Counts every database touch: sessions opened and connection attempts."""

    def __init__(self, app: FastAPI) -> None:
        self.sessions = 0
        self.connects = 0
        self.statements = 0
        inner = app.state.session_factory
        engine: Engine | None = app.state.engine
        if inner is not None:

            def counting_factory(*args: Any, **kwargs: Any) -> Any:
                self.sessions += 1
                return inner(*args, **kwargs)

            app.state.session_factory = counting_factory
        if engine is not None:
            event.listen(engine, "do_connect", self._on_connect)
            event.listen(engine, "before_cursor_execute", self._on_statement)

    def _on_connect(self, *_: Any) -> None:
        self.connects += 1

    def _on_statement(self, *_: Any) -> None:
        self.statements += 1

    def reset(self) -> None:
        """Forget the test's own setup queries (row counts, seeding)."""
        self.sessions = self.connects = self.statements = 0

    @property
    def touched(self) -> bool:
        return bool(self.sessions or self.connects or self.statements)


Harness = tuple[TestClient, CountingService, DbProbe, FastAPI]


@pytest.fixture
def make_harness() -> Iterator[Callable[..., Harness]]:
    from app.main import create_app

    opened: list[TestClient] = []

    def _make(settings: Settings, engine: Engine | None = None) -> Harness:
        app = create_app(settings, engine=engine)
        probe = DbProbe(app)
        svc = CountingService(FakeChatClient(classification=j("GENERAL_QUESTION")))
        app.dependency_overrides[get_assistant_service] = lambda: svc
        client = TestClient(app, raise_server_exceptions=False)
        client.__enter__()
        opened.append(client)
        return client, svc, probe, app

    yield _make
    for client in opened:
        client.__exit__(None, None, None)


@pytest.fixture(params=["unconfigured", "unreachable"])
def offline(request: pytest.FixtureRequest, make_harness: Callable[..., Harness]) -> Harness:
    url = "" if request.param == "unconfigured" else UNREACHABLE_PG
    return make_harness(dev_settings(database_url=url))


@pytest.fixture
def online(make_harness: Callable[..., Harness], db_engine: Engine) -> Harness:
    return make_harness(dev_settings(), engine=db_engine)


def expected_body(situation: EmergencySituation, lang: str) -> dict[str, Any]:
    return {
        "kind": "ANSWER",
        "reply": emergency_reply(situation, lang),  # type: ignore[arg-type]
        "language": lang,
        "intent": "GENERAL_QUESTION",
        "params": {},
        "missing": [],
        "control_category": None,
        "executed": False,
    }


def assert_db_unavailable(r: Any) -> None:
    assert r.status_code == 503
    body = r.json()
    assert body["detail"] == "Database unavailable"
    assert body.get("executed") is not True
    assert "p2_01" not in r.text  # no connection detail leaks


def simulator_snapshot(app: FastAPI) -> tuple[dict[Any, Any], Any, Any]:
    demo = app.state.simulator
    return dict(app.state.simulators._items), demo.connection_state, demo.read_comfort()


# ============================================================ emergency, DB offline
@pytest.mark.parametrize(("command", "situation", "lang"), EMERGENCIES)
def test_emergency_answered_while_database_offline(
    offline: Harness, command: str, situation: EmergencySituation, lang: str
) -> None:
    client, svc, probe, app = offline
    sims_before = simulator_snapshot(app)
    r = client.post(URL, json={"command": command})
    assert r.status_code == 200
    assert r.json() == expected_body(situation, lang)
    assert svc.fake.calls == []  # no local-model call
    assert not probe.touched  # no session, no connection attempt, no SQL
    assert simulator_snapshot(app) == sims_before  # no vehicle action


def test_offline_emergency_reply_has_no_personal_data(offline: Harness) -> None:
    client, _, probe, _ = offline
    r = client.post(URL, json={"command": "Xe bị mất phanh rồi"})
    assert r.status_code == 200
    text = r.text
    assert str(DEV_PRINCIPAL_USER_ID) not in text
    assert DEV_PRINCIPAL_DISPLAY_NAME not in text
    assert not probe.touched


def test_offline_emergency_keeps_correlation_id(offline: Harness) -> None:
    client, _, _, _ = offline
    cid = "p2-01-emergency-offline"
    r = client.post(URL, json={"command": "My car is on fire"}, headers={"X-Correlation-ID": cid})
    assert r.status_code == 200
    assert r.headers["X-Correlation-ID"] == cid


def test_repeated_offline_emergencies_never_touch_database(offline: Harness) -> None:
    client, svc, probe, _ = offline
    for command, _, _ in EMERGENCIES:
        assert client.post(URL, json={"command": command}).json()["executed"] is False
    assert svc.fake.calls == []
    assert not probe.touched


# ====================================================== everything else, DB offline
@pytest.mark.parametrize("command", NORMAL + LOOKALIKES + VEHICLE_CONTROL)
def test_non_emergency_still_503_while_database_offline(offline: Harness, command: str) -> None:
    client, svc, _, app = offline
    sims_before = simulator_snapshot(app)
    assert_db_unavailable(client.post(URL, json={"command": command}))
    assert svc.handled == 0 and svc.fake.calls == []  # stopped before the AI Brain
    assert simulator_snapshot(app) == sims_before


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("GET", "/api/vehicles", None),
        ("GET", "/api/reminders", None),
        (
            "POST",
            "/api/reminders",
            {"title": "Mất phanh", "remind_at": "2030-01-01T08:00:00+07:00"},
        ),
    ],
)
def test_data_routes_unchanged_while_database_offline(
    offline: Harness, method: str, path: str, payload: dict[str, Any] | None
) -> None:
    client, _, _, _ = offline
    r = client.request(method, path, json=payload)
    assert r.status_code == 503
    assert r.json()["detail"] == "Database unavailable"


# ============================================================ authentication kept
@pytest.mark.parametrize("url", ["", UNREACHABLE_PG])
def test_emergency_still_requires_authentication(
    make_harness: Callable[..., Harness], url: str
) -> None:
    settings = Settings(_env_file=None, env="test", database_url=url)  # no dev principal
    client, svc, probe, _ = make_harness(settings)
    for headers in ({}, {"Authorization": "Bearer abc.def"}):
        r = client.post(URL, json={"command": "Xe bị mất phanh rồi"}, headers=headers)
        assert r.status_code == 401
        assert r.headers["WWW-Authenticate"] == "Bearer"
        assert "reply" not in r.json()
    assert svc.fake.calls == [] and not probe.touched


def test_emergency_refused_outside_development_even_if_guard_bypassed(
    make_harness: Callable[..., Harness],
) -> None:
    unsafe = Settings.model_construct(
        env="production",
        dev_principal_enabled=True,
        database_url="",
        cors_origins="https://aura.example",
        log_level="INFO",
        default_timezone="Asia/Ho_Chi_Minh",
    )
    client, _, _, _ = make_harness(unsafe)
    assert client.post(URL, json={"command": "Cứu tôi với!"}).status_code == 401


def test_invalid_emergency_body_still_422(offline: Harness) -> None:
    client, svc, probe, _ = offline
    r = client.post(URL, json={"command": "Xe bị mất phanh", "user_id": "someone-else"})
    assert r.status_code == 422
    assert svc.fake.calls == [] and not probe.touched


# =============================================================== DB online
@pytest.mark.parametrize(("command", "situation", "lang"), EMERGENCIES[:1] + EMERGENCIES[-4:-3])
def test_emergency_with_database_online_reads_and_writes_nothing(
    online: Harness, db_engine: Engine, command: str, situation: EmergencySituation, lang: str
) -> None:
    client, svc, probe, app = online
    before = _row_counts(db_engine)
    sims_before = simulator_snapshot(app)
    probe.reset()
    r = client.post(URL, json={"command": command})
    assert r.status_code == 200
    assert r.json() == expected_body(situation, lang)
    assert svc.fake.calls == []
    assert not probe.touched  # not one session, connection or SQL statement
    assert _row_counts(db_engine) == before
    assert simulator_snapshot(app) == sims_before


def test_online_emergency_does_not_expose_stored_personal_data(
    online: Harness, db_engine: Engine
) -> None:
    from sqlalchemy.orm import Session

    with Session(db_engine) as s:
        s.add(User(id=DEV_PRINCIPAL_USER_ID, display_name=DEV_PRINCIPAL_DISPLAY_NAME))
        s.flush()
        s.add(
            Reminder(
                owner_id=DEV_PRINCIPAL_USER_ID,
                title="Đón con ở trường Lê Lợi",
                reminder_type=ReminderType.GENERAL,
                remind_at=datetime(2030, 1, 1, 1, 0, tzinfo=UTC),
            )
        )
        s.add(
            Vehicle(
                owner_id=DEV_PRINCIPAL_USER_ID,
                display_name="Xe nhà riêng",
                make="Toyota",
                model="Vios",
                year=2020,
                fuel_type=FuelType.GASOLINE,
                adapter_type=AdapterType.SIMULATOR,
            )
        )
        s.commit()
    client, _, _, _ = online
    text = client.post(URL, json={"command": "Xe tôi vừa va chạm với xe máy"}).text
    for private in ("Lê Lợi", "Xe nhà riêng", "Toyota", "Vios", str(DEV_PRINCIPAL_USER_ID)):
        assert private not in text


def test_normal_question_with_database_online_unchanged(online: Harness, db_engine: Engine) -> None:
    client, svc, _, _ = online
    r = client.post(URL, json={"command": "Phanh ABS là gì?"})
    assert r.status_code == 200
    assert r.json()["reply"] == "Bạn nên giảm tốc độ khi trời mưa."
    assert r.json()["executed"] is False
    assert len(svc.fake.calls) == 2  # classify + answer, as before
    assert _row_counts(db_engine)["users"] == 1  # database step of auth still runs


def test_vehicle_control_with_database_online_still_not_executed(
    online: Harness, db_engine: Engine
) -> None:
    client, svc, _, app = online
    svc.fake.classification = j("SET_CLIMATE", {"temperature_c": 22})
    sims_before = simulator_snapshot(app)
    r = client.post(URL, json={"command": "Bật điều hòa 22 độ"})
    assert r.status_code == 200
    assert r.json()["kind"] == "NOT_EXECUTED" and r.json()["executed"] is False
    level4 = client.post(URL, json={"command": "Đạp phanh"}).json()
    assert level4["kind"] == "UNSUPPORTED" and level4["executed"] is False
    assert _row_counts(db_engine).get("vehicle_action_history", 0) == 0
    assert simulator_snapshot(app) == sims_before


def test_database_recovers_after_offline_emergency(
    make_harness: Callable[..., Harness], db_engine: Engine
) -> None:
    # Emergency answered with no DB; later, once a DB is present, normal flow provisions.
    client, _, _, app = make_harness(dev_settings(), engine=db_engine)
    assert client.post(URL, json={"command": "SOS"}).status_code == 200
    assert not getattr(app.state, "dev_user_ready", False)  # emergency did not provision
    assert client.post(URL, json={"command": "Xin chào"}).status_code == 200
    assert app.state.dev_user_ready is True


# ======================================================================= units
class _State:
    def __init__(self, settings: Settings, factory: Any = None) -> None:
        self.settings = settings
        self.session_factory = factory


class _Req:
    def __init__(self, settings: Settings, factory: Any = None) -> None:
        self.app = type("A", (), {"state": _State(settings, factory)})()


def test_authenticate_request_needs_no_database() -> None:
    def no_db(*_: Any, **__: Any) -> Any:
        raise AssertionError("database must not be used")

    principal = authenticate_request(_Req(dev_settings(), no_db))  # type: ignore[arg-type]
    assert principal.user_id == DEV_PRINCIPAL_USER_ID


def test_authenticate_request_rejects_without_principal() -> None:
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as info:
        authenticate_request(_Req(Settings(_env_file=None, env="test")))  # type: ignore[arg-type]
    assert info.value.status_code == 401


def test_provision_principal_requires_database() -> None:
    req = _Req(dev_settings(), None)
    principal = authenticate_request(req)  # type: ignore[arg-type]
    with pytest.raises(DatabaseUnavailableError):
        provision_principal(req, principal)  # type: ignore[arg-type]


def test_service_handle_emergency_is_pure() -> None:
    svc = CountingService(FakeChatClient())
    reply = svc.handle_emergency("Xe bị mất phanh rồi")
    assert reply is not None and reply.executed is False
    assert reply.emergency is S.BRAKE_FAILURE
    assert svc.handle_emergency("Phanh ABS là gì?") is None
    assert svc.handle_emergency("   ") is None
    assert svc.handle_emergency("?!") is None
    assert svc.fake.calls == []
    assert svc.handle("Xe bị mất phanh rồi") == reply  # same reply as the full flow
