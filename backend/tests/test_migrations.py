"""Migration tests.

- SQLite: upgrade -> no drift vs models -> constraint checks -> downgrade.
- PostgreSQL offline SQL generation (no connection needed).
- Real PostgreSQL round-trip only if AURA_TEST_DATABASE_URL is set
  (must point to a disposable database: it is upgraded then downgraded).
"""

import io
import os
import uuid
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

        def add_vehicle(**overrides: object) -> None:
            params = {
                "id": uuid.uuid4(),
                "owner": owner,
                "fuel": "GASOLINE",
                "adapter": "SIMULATOR",
                "active": False,
                "year": 2024,
            } | overrides
            if engine.dialect.name == "sqlite":
                params["id"] = params["id"].hex  # type: ignore[union-attr]
                params["owner"] = params["owner"].hex  # type: ignore[union-attr]
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO vehicles (id, owner_id, display_name, fuel_type, "
                        "adapter_type, is_active, year) VALUES "
                        "(:id, :owner, 'Car', :fuel, :adapter, :active, :year)"
                    ),
                    params,
                )

        add_vehicle(active=True)
        add_vehicle(active=False)
        with pytest.raises(IntegrityError):
            add_vehicle(active=True)  # second active vehicle for same owner
        with pytest.raises(IntegrityError):
            add_vehicle(fuel="ROCKET")  # enum check
        with pytest.raises(IntegrityError):
            add_vehicle(year=1800)  # year range
        with pytest.raises(IntegrityError):
            add_vehicle(owner=uuid.uuid4())  # FK
    finally:
        engine.dispose()

    command.downgrade(cfg, "base")
    engine = create_engine(url)
    try:
        assert not ({"users", "vehicles"} & set(inspect(engine).get_table_names()))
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


@pytest.mark.skipif(
    not os.environ.get("AURA_TEST_DATABASE_URL"),
    reason="AURA_TEST_DATABASE_URL not set (disposable PostgreSQL database)",
)
def test_postgresql_round_trip() -> None:
    _assert_round_trip(os.environ["AURA_TEST_DATABASE_URL"])
