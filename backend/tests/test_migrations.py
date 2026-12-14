"""Migration tests.

- SQLite: upgrade -> no drift vs models -> constraint checks ->
  downgrade 0003->0002 and 0002->0001 (earlier data kept) -> upgrade again ->
  downgrade base.
- PostgreSQL offline SQL generation (no connection needed).
- Real PostgreSQL round-trip only if AURA_TEST_DATABASE_URL is set
  (must point to a disposable database: it is upgraded then downgraded).
"""

import io
import os
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from app.models import Base

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _config(url: str, buffer: io.StringIO | None = None) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"), output_buffer=buffer)
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.attributes["database_url"] = url
    cfg.attributes["configure_logger"] = False
    return cfg


def _assert_round_trip(url: str) -> None:
    cfg = _config(url)
    command.upgrade(cfg, "head")
    engine = create_engine(url)
    try:
        with engine.connect() as conn:
            diff = compare_metadata(
                MigrationContext.configure(conn, opts={"compare_type": True}), Base.metadata
            )
        assert diff == [], f"models and migrations drifted: {diff}"
        assert {"users", "vehicles"} <= set(inspect(engine).get_table_names())

        owner = uuid.uuid4()
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO users (id, display_name) VALUES (:id, 'Driver')"),
                {"id": owner.hex if engine.dialect.name == "sqlite" else owner},
            )

        def dbid(u: uuid.UUID) -> object:
            return u.hex if engine.dialect.name == "sqlite" else u

        def add_vehicle(**overrides: object) -> uuid.UUID:
            vid = uuid.uuid4()
            params = {
                "id": dbid(vid),
                "owner": dbid(owner),
                "fuel": "GASOLINE",
                "adapter": "SIMULATOR",
                "active": False,
                "year": 2024,
            } | overrides
            if isinstance(params["owner"], uuid.UUID):
                params["owner"] = dbid(params["owner"])
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO vehicles (id, owner_id, display_name, fuel_type, "
                        "adapter_type, is_active, year) VALUES "
                        "(:id, :owner, 'Car', :fuel, :adapter, :active, :year)"
                    ),
                    params,
                )
            return vid

        car = add_vehicle(active=True)
        add_vehicle(active=False)
        with pytest.raises(IntegrityError):
            add_vehicle(active=True)  # second active vehicle for same owner
        with pytest.raises(IntegrityError):
            add_vehicle(fuel="ROCKET")  # enum check
        with pytest.raises(IntegrityError):
            add_vehicle(year=1800)  # year range
        with pytest.raises(IntegrityError):
            add_vehicle(owner=uuid.uuid4())  # FK

        # ---- 0002: vehicle_action_history ----------------------------------
        insert_action = (
            "INSERT INTO vehicle_action_history (id, vehicle_id, user_id, action, parameters, "
            "adapter_type, status, correlation_id, completed_at) VALUES (:id, :vehicle, :user, "
            "'CLIMATE_SET_TEMPERATURE', CAST(:params AS JSONB), 'SIMULATOR', :status, "
            "'cid-1234', :done)"
        )
        if engine.dialect.name != "postgresql":
            insert_action = insert_action.replace("CAST(:params AS JSONB)", ":params")

        def add_action(**overrides: object) -> None:
            params = {
                "id": dbid(uuid.uuid4()),
                "vehicle": dbid(car),
                "user": dbid(owner),
                "status": "SUCCESS",
                "params": '{"temperature_c": 22}',
                "done": datetime.now(UTC),
            } | overrides
            with engine.begin() as conn:
                conn.execute(
                    text(insert_action),
                    params,
                )

        add_action()
        add_action(status="PENDING", done=None)
        with pytest.raises(IntegrityError):
            add_action(status="PENDING")  # PENDING must not have completed_at
        with pytest.raises(IntegrityError):
            add_action(status="SUCCESS", done=None)  # finished must have completed_at
        with pytest.raises(IntegrityError):
            add_action(status="DONE")  # enum check
        with pytest.raises(IntegrityError):
            add_action(vehicle=dbid(uuid.uuid4()))  # FK vehicles
        with pytest.raises(IntegrityError):
            add_action(user=dbid(uuid.uuid4()))  # FK users
        with pytest.raises(IntegrityError), engine.begin() as conn:
            # RESTRICT: history is never removed by an implicit cascade.
            conn.execute(text("DELETE FROM vehicles WHERE id = :id"), {"id": dbid(car)})

        insp = inspect(engine)
        fks = {
            (fk["referred_table"], fk["options"].get("ondelete"))
            for fk in insp.get_foreign_keys("vehicle_action_history")
        }
        assert fks == {("vehicles", "RESTRICT"), ("users", "RESTRICT")}
        indexes = {i["name"]: i["column_names"] for i in insp.get_indexes("vehicle_action_history")}
        assert indexes["ix_vehicle_action_history_vehicle_created"] == ["vehicle_id", "created_at"]
        assert indexes["ix_vehicle_action_history_user_created"] == ["user_id", "created_at"]
        assert indexes["ix_vehicle_action_history_pending"] == ["created_at"]

        # ---- 0003: reminders ------------------------------------------------
        def add_reminder(**overrides: object) -> uuid.UUID:
            rid = uuid.uuid4()
            params = {
                "id": dbid(rid),
                "owner": dbid(owner),
                "vehicle": None,
                "type": "MAINTENANCE",
                "status": "PENDING",
                "at": datetime(2027, 1, 1, 1, 0, tzinfo=UTC),
                "done": None,
            } | overrides
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO reminders (id, owner_id, vehicle_id, title, reminder_type, "
                        "remind_at, status, completed_at) VALUES (:id, :owner, :vehicle, "
                        "'Thay dầu', :type, :at, :status, :done)"
                    ),
                    params,
                )
            return rid

        spare = add_vehicle()  # vehicle without history: may be deleted
        linked = add_reminder(vehicle=dbid(spare))
        add_reminder(status="COMPLETED", done=datetime.now(UTC))
        with pytest.raises(IntegrityError):
            add_reminder(status="COMPLETED")  # COMPLETED needs completed_at
        with pytest.raises(IntegrityError):
            add_reminder(status="PENDING", done=datetime.now(UTC))
        with pytest.raises(IntegrityError):
            add_reminder(status="DONE")  # status check
        with pytest.raises(IntegrityError):
            add_reminder(type="BIRTHDAY")  # type check
        with pytest.raises(IntegrityError):
            add_reminder(owner=dbid(uuid.uuid4()))  # FK users
        with pytest.raises(IntegrityError):
            add_reminder(vehicle=dbid(uuid.uuid4()))  # FK vehicles
        with engine.begin() as conn:
            # SET NULL: deleting the vehicle keeps the reminder, unlinked.
            conn.execute(text("DELETE FROM vehicles WHERE id = :id"), {"id": dbid(spare)})
            row = conn.execute(
                text("SELECT vehicle_id FROM reminders WHERE id = :id"), {"id": dbid(linked)}
            ).one()
            assert row[0] is None

        insp = inspect(engine)
        fks = {
            (fk["referred_table"], fk["options"].get("ondelete"))
            for fk in insp.get_foreign_keys("reminders")
        }
        assert fks == {("vehicles", "SET NULL"), ("users", "RESTRICT")}
        indexes = {i["name"]: i["column_names"] for i in insp.get_indexes("reminders")}
        assert indexes["ix_reminders_owner_status_remind_at"] == ["owner_id", "status", "remind_at"]
        assert indexes["ix_reminders_vehicle_id"] == ["vehicle_id"]
    finally:
        engine.dispose()

    def counts() -> tuple[int, int]:
        eng = create_engine(url)
        try:
            with eng.connect() as conn:
                return (
                    conn.scalar(text("SELECT COUNT(*) FROM users")),
                    conn.scalar(text("SELECT COUNT(*) FROM vehicles")),
                )  # type: ignore[return-value]
        finally:
            eng.dispose()

    def tables() -> set[str]:
        eng = create_engine(url)
        try:
            return set(inspect(eng).get_table_names())
        finally:
            eng.dispose()

    # 0003 -> 0002: only reminders go away; earlier data is untouched.
    command.downgrade(cfg, "0002")
    assert "reminders" not in tables()
    assert "vehicle_action_history" in tables()
    assert counts() == (1, 2)
    command.upgrade(cfg, "head")
    assert "reminders" in tables()

    # 0002 -> 0001: only the new table goes away; Task 1-3 data is untouched.
    command.downgrade(cfg, "0001")
    assert "vehicle_action_history" not in tables()
    assert counts() == (1, 2)
    # 0001 -> 0002 again.
    command.upgrade(cfg, "head")
    assert "vehicle_action_history" in tables()
    assert counts() == (1, 2)

    command.downgrade(cfg, "base")
    engine = create_engine(url)
    try:
        assert not (
            {"users", "vehicles", "vehicle_action_history", "reminders"}
            & set(inspect(engine).get_table_names())
        )
    finally:
        engine.dispose()


def test_sqlite_round_trip(tmp_path: Path) -> None:
    url = f"sqlite:///{(tmp_path / 'm.db').as_posix()}"
    # SQLite enforces FKs only when enabled per connection.
    from sqlalchemy import event
    from sqlalchemy.engine import Engine

    @event.listens_for(Engine, "connect")
    def _fk_on(dbapi_conn, _record):  # noqa: ANN001
        if type(dbapi_conn).__module__.startswith("sqlite3"):
            dbapi_conn.execute("PRAGMA foreign_keys=ON")

    try:
        _assert_round_trip(url)
    finally:
        event.remove(Engine, "connect", _fk_on)


def test_postgresql_offline_sql() -> None:
    buf = io.StringIO()
    command.upgrade(_config("postgresql+pg8000://u:p@localhost/x", buf), "head", sql=True)
    sql = buf.getvalue()
    assert "CREATE TABLE users" in sql
    assert "CREATE TABLE vehicles" in sql
    assert (
        "CREATE UNIQUE INDEX uq_vehicles_owner_active ON vehicles (owner_id) WHERE is_active" in sql
    )
    assert "ON DELETE RESTRICT" in sql
    # 0002
    assert "CREATE TABLE vehicle_action_history" in sql
    assert "parameters JSONB NOT NULL" in sql
    assert "CONSTRAINT ck_vehicle_action_history_completed_iff_not_pending" in sql
    assert (
        "CREATE INDEX ix_vehicle_action_history_pending ON vehicle_action_history (created_at) "
        "WHERE status = 'PENDING'" in sql
    )
    assert "UPDATE alembic_version SET version_num='0002'" in sql
    # 0003
    assert "CREATE TABLE reminders" in sql
    assert "remind_at TIMESTAMP WITH TIME ZONE NOT NULL" in sql
    assert "CONSTRAINT ck_reminders_completed_at_iff_completed" in sql
    assert "ON DELETE SET NULL" in sql
    assert "UPDATE alembic_version SET version_num='0003'" in sql


@pytest.mark.skipif(
    not os.environ.get("AURA_TEST_DATABASE_URL"),
    reason="AURA_TEST_DATABASE_URL not set (disposable PostgreSQL database)",
)
def test_postgresql_round_trip() -> None:
    _assert_round_trip(os.environ["AURA_TEST_DATABASE_URL"])
