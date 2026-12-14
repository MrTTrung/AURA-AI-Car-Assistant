import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from tests.conftest import dev_settings


def create_app(*args, **kwargs):  # noqa: ANN002, ANN003
    from app.main import create_app as _create_app

    return _create_app(*args, **kwargs)


@pytest.mark.parametrize("env", ["production", "test"])
def test_dev_principal_rejected_outside_development(env):
    with pytest.raises(ValidationError, match="only allowed when AURA_ENV=development"):
        Settings(_env_file=None, env=env, dev_principal_enabled=True)


def test_app_refuses_to_start_in_production_with_dev_principal(monkeypatch):
    monkeypatch.setenv("AURA_ENV", "production")
    monkeypatch.setenv("AURA_DEV_PRINCIPAL_ENABLED", "true")
    with pytest.raises(ValidationError):
        create_app(Settings(_env_file=None))


def test_request_refused_if_guard_bypassed(db_engine):
    # Defence in depth: even if validation were bypassed, no dev identity in production.
    unsafe = Settings.model_construct(
        env="production",
        dev_principal_enabled=True,
        database_url="",
        cors_origins="https://aura.example",
        log_level="INFO",
        default_timezone="Asia/Ho_Chi_Minh",
    )
    with TestClient(create_app(unsafe, engine=db_engine)) as c:
        r = c.get("/api/vehicles")
    assert r.status_code == 401


def test_dev_principal_disabled_means_unauthenticated(db_engine):
    with TestClient(create_app(dev_settings(dev_principal_enabled=False), engine=db_engine)) as c:
        r = c.get("/api/vehicles")
    assert r.status_code == 401
    assert r.headers["WWW-Authenticate"] == "Bearer"


def test_vehicles_without_database_returns_503():
    with TestClient(create_app(dev_settings())) as c:
        r = c.get("/api/vehicles")
    assert r.status_code == 503
    assert r.json()["detail"] == "Database unavailable"


def test_database_errors_do_not_leak_details():
    settings = dev_settings(database_url="postgresql+pg8000://secret_user:secret_pw@127.0.0.1:1/x")
    with TestClient(create_app(settings), raise_server_exceptions=False) as c:
        r = c.get("/api/vehicles")
    assert r.status_code == 503
    assert "secret" not in r.text
    assert set(r.json()) == {"detail", "correlation_id"}


def test_unexpected_errors_are_generic(dev_app):
    @dev_app.get("/api/_boom")
    def boom() -> None:
        raise RuntimeError("internal detail: password=hunter2")

    with TestClient(dev_app, raise_server_exceptions=False) as c:
        r = c.get("/api/_boom")
    assert r.status_code == 500
    assert r.json()["detail"] == "Internal server error"
    assert "hunter2" not in r.text


def test_startup_error_does_not_echo_secrets(monkeypatch):
    monkeypatch.setenv("AURA_ENV", "production")
    monkeypatch.setenv("AURA_DEV_PRINCIPAL_ENABLED", "true")
    monkeypatch.setenv("AURA_DATABASE_URL", "postgresql+pg8000://u:topsecret@db/aura")
    with pytest.raises(ValidationError) as info:
        Settings(_env_file=None)
    assert "topsecret" not in str(info.value)
    assert "input_value" not in str(info.value)  # no config values echoed at all
