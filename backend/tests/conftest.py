from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.database.session import get_engine


@pytest.fixture(autouse=True)
def _isolated_settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Tests never use the developer's backend/.env or real database."""
    monkeypatch.setenv("AURA_ENV", "test")
    monkeypatch.setenv("AURA_DATABASE_URL", "")
    get_settings.cache_clear()
    get_engine.cache_clear()
    yield
    get_settings.cache_clear()
    get_engine.cache_clear()


@pytest.fixture
def client() -> Iterator[TestClient]:
    from app.main import create_app

    app = create_app(Settings(_env_file=None, env="test", database_url=""))
    with TestClient(app) as c:
        yield c
