from sqlalchemy import create_engine

from app.core.config import Settings
from app.database.session import check_database


def test_health_ok_without_database(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "degraded"
    assert body["checks"] == {"api": "ok", "database": "not_configured"}
    assert body["version"] == "0.1.0"


def test_correlation_id_generated_and_echoed(client):
    r = client.get("/api/health")
    assert len(r.headers["X-Correlation-ID"]) == 32

    r = client.get("/api/health", headers={"X-Correlation-ID": "abc-12345-xyz"})
    assert r.headers["X-Correlation-ID"] == "abc-12345-xyz"


def test_unsafe_correlation_id_is_replaced(client):
    r = client.get("/api/health", headers={"X-Correlation-ID": "bad id\r\n<script>"})
    assert r.headers["X-Correlation-ID"] != "bad id\r\n<script>"
    assert len(r.headers["X-Correlation-ID"]) == 32


def test_check_database_ok_with_sqlite():
    assert check_database(create_engine("sqlite://")) == "ok"


def test_check_database_unavailable_does_not_raise():
    engine = create_engine(
        "postgresql+pg8000://nobody:x@127.0.0.1:1/none", connect_args={"timeout": 1}
    )
    assert check_database(engine) == "unavailable"


def test_cors_allows_configured_origin_only(client):
    ok = client.options(
        "/api/health",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
    )
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    bad = client.options(
        "/api/health",
        headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in bad.headers


def test_wildcard_cors_rejected_in_production():
    s = Settings(_env_file=None, env="production", cors_origins="*")
    try:
        _ = s.cors_origin_list
    except ValueError:
        return
    raise AssertionError("wildcard CORS must be rejected in production")
