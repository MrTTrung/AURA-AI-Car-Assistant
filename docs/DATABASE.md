# AURA database (draft — revision 0001)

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

## Migration policy
- `python -m alembic upgrade head` / `python -m alembic downgrade -1` (use `python -m`: Windows App Control may block pip-generated `.exe` launchers). Never edit a migration that ran on a shared database — add a new one.
- `tests/test_migrations.py` checks upgrade → no model drift → constraints → downgrade (SQLite),
  PostgreSQL offline SQL, and an optional real PostgreSQL round-trip (`AURA_TEST_DATABASE_URL`).
