# AURA database (draft — revision 0002)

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

## Migration policy
- `python -m alembic upgrade head` / `python -m alembic downgrade -1` (use `python -m`: Windows App Control may block pip-generated `.exe` launchers). Never edit a migration that ran on a shared database — add a new one.
- `tests/test_migrations.py` checks upgrade → no model drift → constraints → downgrade (SQLite),
  PostgreSQL offline SQL, and an optional real PostgreSQL round-trip (`AURA_TEST_DATABASE_URL`).
