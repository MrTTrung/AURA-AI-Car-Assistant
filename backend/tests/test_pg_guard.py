"""The guard that keeps destructive PostgreSQL tests away from real data."""

import pytest

from tests.conftest import check_disposable_database


@pytest.mark.parametrize("name", ["aura_test", "AURA_TEST_2", "test_aura"])
def test_empty_test_database_is_allowed(name):
    assert check_disposable_database(name, set()) is None
    assert check_disposable_database(name, {"alembic_version"}) is None


@pytest.mark.parametrize("name", ["aura", "postgres", "production", ""])
def test_database_without_test_in_name_is_refused(name):
    assert "does not contain 'test'" in check_disposable_database(name, set())


def test_non_empty_test_database_is_refused():
    reason = check_disposable_database("aura_test", {"alembic_version", "users", "vehicles"})
    assert reason == "database is not empty (tables: users, vehicles)"


def test_pg_fixture_refuses_non_postgresql_url(monkeypatch):
    # The fixture fails before touching anything when the URL is not PostgreSQL.
    from tests import conftest

    monkeypatch.setenv(conftest.TEST_DATABASE_ENV, "sqlite:///x.db")
    with pytest.raises(pytest.fail.Exception, match="must be a PostgreSQL URL"):
        conftest.pg_test_url.__wrapped__()


def test_pg_fixture_refuses_non_test_database_without_connecting(monkeypatch):
    from tests import conftest

    # Port 1 is never listening: reaching the network would raise a connection error.
    monkeypatch.setenv(conftest.TEST_DATABASE_ENV, "postgresql+pg8000://u:p@127.0.0.1:1/aura")
    with pytest.raises(pytest.fail.Exception, match="does not contain 'test'"):
        conftest.pg_test_url.__wrapped__()
