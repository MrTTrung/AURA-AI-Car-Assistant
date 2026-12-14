# AURA database (draft — revision 0003)

PostgreSQL via SQLAlchemy 2 (pg8000 driver) and Alembic. Schema is a minimal foundation;
the remaining BA tables are added with their modules. Final schema, retention and
soft-delete policy are still open decisions (CLAUDE.md §17.10).

## Conventions
- UUID primary keys (generated in the application).
- `created_at` / `updated_at`: `timestamptz`, server default `now()`; stored in UTC, displayed in the user's timezone.
- Enums stored as `VARCHAR(20)` + `CHECK` (easier to evolve than native PG enums).
- Deterministic constraint names (`pk_`, `fk_`, `ck_`, `ix_`, `uq_` prefixes).

## `users`
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| display_name | varchar(100) | not null |
| timezone | varchar(64) | default `Asia/Ho_Chi_Minh` |
| preferred_language | varchar(10) | default `vi` |
| created_at, updated_at | timestamptz | |

No auth columns yet — added once the authentication method is decided.

## `vehicles`
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| owner_id | uuid FK → users.id | `ON DELETE RESTRICT`, indexed |
| display_name | varchar(100) | not null |
| make, model | varchar(60) | nullable |
| year | smallint | CHECK 1900–2100 |
| fuel_type | GASOLINE/DIESEL/HYBRID/PHEV/EV/OTHER | |
| tank_capacity_l, battery_capacity_kwh | numeric(6,2) | CHECK > 0 |
| adapter_type | SIMULATOR/ANDROID/OBD2/OEM | |
| connection_status | CONNECTED/DISCONNECTED/ERROR | default DISCONNECTED |
| is_active | boolean | default false; partial unique index ⇒ max one active vehicle per owner |
| created_at, updated_at | timestamptz | |

License plate is intentionally not stored yet (sensitive; protection approach pending).

## `vehicle_action_history` (revision 0002)
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| vehicle_id | uuid FK → vehicles.id | `ON DELETE RESTRICT` |
| user_id | uuid FK → users.id | `ON DELETE RESTRICT`; requesting principal |
| action | varchar(64) | as requested (validated pattern) |
| parameters | JSONB (JSON on SQLite) | sanitized: numbers/booleans of allowlisted keys only |
| adapter_type | SIMULATOR/ANDROID/OBD2/OEM | |
| status | PENDING/SUCCESS/FAILED/REJECTED | |
| result | JSONB, nullable | `{"state": …}` or `{"reason_code", "message"}` — never secrets |
| correlation_id | varchar(64) | request correlation id |
| created_at | timestamptz | UTC |
| completed_at | timestamptz, nullable | CHECK: NULL **iff** status = PENDING |

Indexes: `(vehicle_id, created_at)`, `(user_id, created_at)`, partial `(created_at) WHERE status = 'PENDING'`
(stuck-record detection).

Deletion policy (owner decision, Task 5): action history is kept. The RESTRICT FKs mean history is
never removed implicitly, and the service never deletes it explicitly either: a vehicle with any
history row is not physically deleted (`DELETE` ⇒ 409, "deactivate it instead"). Only vehicles
without history can be deleted. Retention for history is not yet decided.

Active vehicle: `vehicles.is_active` + partial unique index `uq_vehicles_owner_active`
(`owner_id WHERE is_active`) ⇒ at most one active vehicle per owner (no new migration was needed).
Activation clears the previous active vehicle in the same transaction, after locking the owner's
`users` row so concurrent activations are serialised (PostgreSQL row lock).

## `reminders` (revision 0003)

| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| owner_id | uuid FK → users.id | `ON DELETE RESTRICT` |
| vehicle_id | uuid FK → vehicles.id, nullable | `ON DELETE SET NULL` |
| title | varchar(200) | required, trimmed, 1–200 (API) |
| description | varchar(2000), nullable | empty ⇒ NULL |
| reminder_type | varchar(20) + CHECK | `GENERAL` `MAINTENANCE` `FUEL_CHARGE` `APPOINTMENT` `DOCUMENT` |
| remind_at | timestamptz | absolute instant, stored UTC |
| status | varchar(20) + CHECK | `PENDING` (default) `COMPLETED` `CANCELLED` |
| completed_at | timestamptz, nullable | CHECK: set ⇔ status = `COMPLETED` |
| created_at, updated_at | timestamptz | |

Indexes: `(owner_id, status, remind_at)` (list/filter/due queries per user), `(vehicle_id)`.

Owner decisions (2026-12-14, Task 6):
- Five reminder types (above). Adding a value is a new migration; renaming/removing one needs a data migration.
- Deleting a vehicle keeps its reminders and unlinks them. The service sets `vehicle_id = NULL`
  explicitly in the same transaction; the FK `SET NULL` is the database-level safety net.
- `DELETE /api/reminders/{id}?confirm=true` is a hard delete (personal data the user can remove);
  `CANCELLED` keeps a reminder without deleting it. No soft delete.
- `remind_at` must be sent with a UTC offset; naive times are rejected (422).

Not included (no decision yet): recurrence, notification channels, per-user timezone setting.

## Migration policy
- `python -m alembic upgrade head` / `python -m alembic downgrade -1` (use `python -m`: Windows App Control may block pip-generated `.exe` launchers). Never edit a migration that ran on a shared database — add a new one.
- The Alembic CLI uses `AURA_DATABASE_URL` (environment first, then `backend/.env`), so run it from `backend/`.
  **Never downgrade the development (`aura`) or a production database**: downgrade drops tables and data.
  Downgrades are exercised only by the tests, on a disposable test database.
- `tests/test_migrations.py` checks upgrade → no model drift → constraints → downgrade (SQLite),
  PostgreSQL offline SQL, and an optional real PostgreSQL round-trip (`AURA_TEST_DATABASE_URL`).
- Real-PostgreSQL tests are guarded by the `pg_test_url` fixture (`tests/conftest.py`): the URL
  must be PostgreSQL, the database name must contain `test` (checked before connecting) and the
  database must hold no table other than `alembic_version`; otherwise the test fails (not skips).
  Setup and PowerShell commands: README, section "Test trên PostgreSQL thật".
- Constraint violations are asserted by SQLSTATE on PostgreSQL (`23505` unique, `23503` foreign
  key, `23001` `ON DELETE RESTRICT`, `23514` check), because pg8000 raises `IntegrityError` only
  for `23505`. API mapping of these errors: `docs/API_SPEC.md`, "Database errors".

## PostgreSQL verification

Snapshot at the acceptance of **Task 9.2 (2026-12-14)**, commit `4bcfcba` on
`feature/postgres-integrity-errors`. Later changes are not covered by these results.

| Item | Result |
|---|---|
| Server / driver | PostgreSQL 18.6, pg8000 1.31.8 (SQLAlchemy 2.1.10, Alembic 1.20.1) |
| Development database `aura` | `alembic upgrade head` from empty ⇒ `0003 (head)`; no drift between models and schema |
| `test_postgresql_round_trip` (on `aura_test`) | Passed: upgrade 0001→0003, no drift, constraints with exact SQLSTATE, `SET NULL` on reminders, downgrade 0002/0001/base with earlier data kept |
| `test_concurrent_activation_postgresql` (on `aura_test`) | Passed: 16 concurrent activations, exactly one active vehicle |
| Backend suite with PostgreSQL enabled | 258 passed, 0 skipped |
| Frontend | 69 tests passed |
| Static checks / build | Ruff lint + format, oxlint, TypeScript, production build: passed |

Tests ran sequentially against the disposable `aura_test` only; it was left empty
(`alembic_version` with no row) afterwards.
