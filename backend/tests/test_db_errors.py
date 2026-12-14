"""Database errors are classified by SQLSTATE, not by the driver's exception class.

pg8000 raises ``IntegrityError`` only for unique violations (23505); CHECK (23514)
and foreign-key (23503) violations arrive as ``ProgrammingError``. Class 23 must
still answer 409, every other database error 503, and no response may reveal SQL,
table or constraint names.
"""

import sqlite3

import pg8000.dbapi
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import exc as sa_exc

from app.core.errors import is_integrity_violation, register_exception_handlers, sqlstate_of

SECRET_BITS = (
    "ck_vehicles_year_range",
    "fk_vehicles_owner_id_users",
    "uq_vehicles_owner_active",
    "vehicles",
    "INSERT",
    "Key (owner_id)",
)
STATEMENT = "INSERT INTO vehicles (id, owner_id) VALUES (:id, :owner)"


def pg8000_error(code: str, cls: type[Exception] = pg8000.dbapi.ProgrammingError) -> Exception:
    """What pg8000 actually raises: the server ErrorResponse fields as a dict."""
    return cls(
        {
            "S": "ERROR",
            "C": code,
            "M": 'new row for relation "vehicles" violates check constraint '
            '"ck_vehicles_year_range"',
            "D": "Key (owner_id)=(...) is not present in table users; uq_vehicles_owner_active; "
            "fk_vehicles_owner_id_users",
        }
    )


class PsycopgLikeError(Exception):  # psycopg 3 style
    def __init__(self, sqlstate: str) -> None:
        super().__init__("constraint ck_vehicles_year_range on vehicles")
        self.sqlstate = sqlstate


class Psycopg2LikeError(Exception):  # psycopg2 style
    def __init__(self, pgcode: str) -> None:
        super().__init__("constraint ck_vehicles_year_range on vehicles")
        self.pgcode = pgcode


def wrap(orig: Exception, cls: type[sa_exc.DBAPIError] = sa_exc.ProgrammingError):
    return cls(STATEMENT, {"id": "x", "owner": "y"}, orig)


# ---------------------------------------------------------------- SQLSTATE extraction
@pytest.mark.parametrize(
    ("orig", "expected"),
    [
        (pg8000_error("23514"), "23514"),
        (pg8000_error("23505", pg8000.dbapi.IntegrityError), "23505"),
        (PsycopgLikeError("23503"), "23503"),
        (Psycopg2LikeError("23502"), "23502"),
        (pg8000.dbapi.InterfaceError("connection refused"), None),
        (sqlite3.IntegrityError("UNIQUE constraint failed: vehicles.id"), None),
        (pg8000.dbapi.ProgrammingError({"C": None}), None),  # malformed: ignored
        (pg8000.dbapi.ProgrammingError({"C": "23; DROP"}), None),  # malformed: ignored
        (pg8000.dbapi.ProgrammingError("plain text message"), None),
    ],
)
def test_sqlstate_of(orig, expected):
    assert sqlstate_of(wrap(orig)) == expected


@pytest.mark.parametrize(
    ("err", "integrity"),
    [
        (wrap(pg8000_error("23514")), True),  # CHECK, raised as ProgrammingError
        (wrap(pg8000_error("23503")), True),  # FK, raised as ProgrammingError
        (wrap(pg8000_error("23505", pg8000.dbapi.IntegrityError), sa_exc.IntegrityError), True),
        (wrap(pg8000_error("08006"), sa_exc.OperationalError), False),  # connection failure
        (wrap(pg8000_error("42P01")), False),  # undefined table: a server/schema problem
        # An IntegrityError class whose SQLSTATE says otherwise: SQLSTATE wins.
        (wrap(PsycopgLikeError("40001"), sa_exc.IntegrityError), False),
        # No SQLSTATE at all: fall back to SQLAlchemy's class.
        (
            wrap(sqlite3.IntegrityError("FOREIGN KEY constraint failed"), sa_exc.IntegrityError),
            True,
        ),
        (wrap(sqlite3.OperationalError("database is locked"), sa_exc.OperationalError), False),
        (wrap(pg8000.dbapi.InterfaceError("connection refused"), sa_exc.InterfaceError), False),
    ],
)
def test_is_integrity_violation(err, integrity):
    assert is_integrity_violation(err) is integrity


# ---------------------------------------------------------------------- HTTP mapping
CASES = {
    "check": (wrap(pg8000_error("23514")), 409),
    "foreign-key": (wrap(pg8000_error("23503")), 409),
    "unique": (
        wrap(pg8000_error("23505", pg8000.dbapi.IntegrityError), sa_exc.IntegrityError),
        409,
    ),
    "not-null-psycopg": (wrap(Psycopg2LikeError("23502")), 409),
    "connection-lost": (wrap(pg8000_error("08006"), sa_exc.OperationalError), 503),
    "connection-refused": (
        wrap(pg8000.dbapi.InterfaceError("connection refused"), sa_exc.InterfaceError),
        503,
    ),
    "no-sqlstate-integrity": (
        wrap(
            sqlite3.IntegrityError("UNIQUE constraint failed: vehicles.id"), sa_exc.IntegrityError
        ),
        409,
    ),
    "no-sqlstate-other": (
        wrap(sqlite3.OperationalError("no such table: vehicles"), sa_exc.OperationalError),
        503,
    ),
}


@pytest.fixture
def error_client() -> TestClient:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/boom/{case}")
    def boom(case: str):
        raise CASES[case][0]

    return TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize("case", sorted(CASES))
def test_database_error_http_status_and_no_leak(error_client, case, caplog):
    expected = CASES[case][1]
    r = error_client.get(f"/boom/{case}")
    assert r.status_code == expected
    body = r.json()
    assert set(body) == {"detail", "correlation_id"}
    assert body["detail"] == (
        "Request conflicts with existing data" if expected == 409 else "Database unavailable"
    )
    for bit in SECRET_BITS:
        assert bit not in r.text
    # Logs carry only the driver class and SQLSTATE, never the message or SQL.
    for bit in SECRET_BITS:
        assert bit not in caplog.text
