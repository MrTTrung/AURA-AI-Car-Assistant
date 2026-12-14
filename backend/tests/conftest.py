from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings


@pytest.fixture(autouse=True)
def _isolated_settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Tests never use the developer's backend/.env or real database."""
    monkeypatch.setenv("AURA_ENV", "test")
    monkeypatch.setenv("AURA_DATABASE_URL", "")
    monkeypatch.setenv("AURA_DEV_PRINCIPAL_ENABLED", "false")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def client() -> Iterator[TestClient]:
    """App without database and without dev principal."""
    from app.main import create_app

    app = create_app(Settings(_env_file=None, env="test", database_url=""))
    with TestClient(app) as c:
        yield c


@pytest.fixture
def db_engine() -> Iterator[Engine]:
    """Fresh in-memory SQLite database with the full schema and FK enforcement."""
    from app.models import Base

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _record):  # noqa: ANN001
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


def dev_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "env": "development",
        "database_url": "",
        "dev_principal_enabled": True,
    } | overrides
    return Settings(_env_file=None, **values)  # type: ignore[arg-type]


@pytest.fixture
def dev_app(db_engine: Engine):
    from app.main import create_app

    return create_app(dev_settings(), engine=db_engine)


@pytest.fixture
def dev_client(dev_app) -> Iterator[TestClient]:
    """App in development mode, authenticated as the dev principal, SQLite DB."""
    with TestClient(dev_app) as c:
        yield c
