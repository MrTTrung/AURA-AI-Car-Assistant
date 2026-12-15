# AURA API — implemented endpoints (v0.1.0)

Only endpoints that exist in code are listed. OpenAPI: `GET /openapi.json`, UI at `/docs`.

Common behaviour:
- Every response carries `X-Correlation-ID`. A client may send its own (8–64 chars, `[A-Za-z0-9-]`); otherwise the server generates one.
- Errors: `{"detail": "...", "correlation_id": "..."}` for 404 / 409 / 500 / 503 and business-rule 422s;
  FastAPI's format `{"detail": [...]}` for schema validation 422s and 400/401.
  Responses never include stack traces, SQL or connection details.
- 503 `Database unavailable` when the database is not configured or unreachable.

### Database errors

Database exceptions that reach the API (normally prevented by service-level checks; they
mainly occur on races) are classified by **SQLSTATE**, not by the driver's exception class
(`app/core/errors.py`: `sqlstate_of`, `is_integrity_violation`):

| Condition | Response |
|---|---|
| SQLSTATE class `23` (integrity constraint violation: `23505` unique, `23503` foreign key, `23001` `ON DELETE RESTRICT`, `23514` check, `23502` not null, …) | **409** `Request conflicts with existing data` |
| Any other SQLSTATE (e.g. `08006` connection lost, `42P01` undefined table) | **503** `Database unavailable` |
| No SQLSTATE available (e.g. SQLite, or a connection refused before the server answered) | Fallback on SQLAlchemy's class: `IntegrityError` ⇒ 409, anything else ⇒ 503 |
| Database not configured | **503** `Database unavailable` |

- SQLSTATE is read from the driver exception: psycopg 3 `.sqlstate`, psycopg2 `.pgcode`,
  pg8000 the `"C"` field of the server error dict in `args[0]`. Only a 5-character
  alphanumeric code is accepted; the error message is never parsed.
- Why: pg8000 raises `IntegrityError` only for `23505`; CHECK and foreign-key violations
  arrive as `ProgrammingError` and would otherwise be reported as 503.
- SQLite has no SQLSTATE, so behaviour there is unchanged (`IntegrityError` ⇒ 409).
- The response body is only `{"detail", "correlation_id"}` — no SQL, parameters, table or
  constraint names. Logs record only the driver exception class and the SQLSTATE.

## Authentication

The server resolves a **principal** for every protected request; clients never send a user id.
- Today: *development principal* (`AURA_DEV_PRINCIPAL_ENABLED=true`), a fixed dev user created on first use.
  Allowed **only** with `AURA_ENV=development`; any other environment refuses to start.
- Without a principal: `401 Not authenticated` + `WWW-Authenticate: Bearer`. JWT will replace the dev principal.
- Two steps (`app/core/auth.py`): *authenticate* (server config only, no database) and
  *provision* (create the principal's `users` row; database required ⇒ `503 Database unavailable`).
  Every data route does both before any work.
- Exception, `POST /api/assistant/command` only (P2-01, decision A-22): the request is
  authenticated first (still `401` without a principal, also when the database is down); a
  **recognised emergency** then gets its fixed reply with **no database access** at all, so it
  still works while PostgreSQL is down. Every other command provisions first, so it still gets
  `503 Database unavailable` when the database is down, as before.
- Simulator and health endpoints are unauthenticated (dev/demo, no personal data).

## `GET /api/health`

```json
{
  "status": "ok | degraded",
  "version": "0.1.0",
  "environment": "development | test | production",
  "time": "2026-12-14T08:00:00Z",
  "checks": { "api": "ok", "database": "ok | unavailable | not_configured" }
}
```

`degraded` whenever the database is not `ok`. Connection details are never returned.

## Simulator — `/api/simulator/*`

All return `VehicleStatusResponse` (200).

| Method | Path | Effect |
|---|---|---|
| GET | `/api/simulator/status` | Current simulated status |
| POST | `/api/simulator/connect` | Connection → `CONNECTED` |
| POST | `/api/simulator/disconnect` | Connection → `DISCONNECTED` (all values null) |
| POST | `/api/simulator/fault` | Connection → `ERROR` (all values null) |
| POST | `/api/simulator/mode` | Body `{"mode": "PARKED" \| "DRIVING"}`; 409 if tank empty; 422 if invalid |
| POST | `/api/simulator/reset` | Deterministic initial state, `CONNECTED`, `PARKED` |

### `VehicleStatusResponse`

```json
{
  "vehicle": { "display_name": "AURA Simulator Sedan", "make": "AURA", "model": "Simulator Sedan",
               "year": 2026, "fuel_type": "GASOLINE", "adapter_type": "SIMULATOR", "is_simulated": true },
  "data_source": "SIMULATOR",
  "is_simulated": true,
  "connection": "CONNECTED | DISCONNECTED | ERROR",
  "simulator_mode": "PARKED | DRIVING | null",
  "generated_at": "ISO-8601 UTC",
  "fields": {
    "<key>": {
      "value": "number | boolean | string | null",
      "unit": "string | null",
      "available": true,
      "source": "SIMULATOR",
      "is_simulated": true,
      "updated_at": "ISO-8601 UTC | null",
      "reason": "null | NOT_SUPPORTED | ADAPTER_DISCONNECTED | ADAPTER_ERROR"
    }
  }
}
```

Field keys: `speed_kmh`, `engine_rpm`, `fuel_level_pct`, `ev_battery_pct`, `battery_voltage_v`,
`engine_temp_c`, `odometer_km`, `climate_power`, `climate_target_c`, `media_volume`, `media_muted`.
`vehicle.make`, `vehicle.model`, `vehicle.year` may be `null`.
Rule: `available=false` ⇒ `value=null` and `updated_at=null`.

## Vehicles — `/api/vehicles` (authenticated)

All operations are scoped to the caller's own vehicles. A vehicle owned by someone
else answers **404**, exactly like a missing one (no existence leak).

| Method | Path | Success | Errors |
|---|---|---|---|
| POST | `/api/vehicles` | 201 `VehicleRead` | 401, 422, 503 |
| GET | `/api/vehicles?limit=20&offset=0` | 200 `VehicleList` | 401, 422 (limit 1–100, offset ≥ 0), 503 |
| GET | `/api/vehicles/{vehicle_id}` | 200 `VehicleRead` | 401, 404, 422 (bad UUID), 503 |
| PATCH | `/api/vehicles/{vehicle_id}` | 200 `VehicleRead` | 401, 404, 422, 503 |
| DELETE | `/api/vehicles/{vehicle_id}?confirm=true` | 204 | 400 (no `confirm=true`), 401, 404, 409 (vehicle has action history), 422, 503 |
| GET | `/api/vehicles/active` | 200 `ActiveVehicle` | 401, 503 |
| POST | `/api/vehicles/{vehicle_id}/activate` | 200 `VehicleRead` | 401, 404, 422 (bad UUID), 503 |
| POST | `/api/vehicles/{vehicle_id}/deactivate` | 200 `VehicleRead` | 401, 404, 422 (bad UUID), 503 |

### `VehicleCreate` (unknown fields ⇒ 422, incl. `owner_id`, `user_id`, `id`, `is_active`, `connection_status`)

| Field | Type | Rules |
|---|---|---|
| display_name | string | required, trimmed, 1–100 |
| make, model | string \| null | trimmed, 1–60 |
| year | int \| null | 1900–2100 |
| fuel_type | `GASOLINE` `DIESEL` `HYBRID` `PHEV` `EV` `OTHER` | required |
| tank_capacity_l | number \| null | > 0, ≤ 4 integer digits, ≤ 2 decimals; must be null for `EV` |
| battery_capacity_kwh | number \| null | same; must be null for `GASOLINE`/`DIESEL` |
| adapter_type | `SIMULATOR` | default `SIMULATOR`; other adapters rejected in Phase A |

### `VehicleUpdate`
Same fields, all optional; only fields present in the body change. `null` clears optional
fields; `null` for `display_name`, `fuel_type`, `adapter_type` ⇒ 422; empty body ⇒ 422.
Fuel/capacity consistency is checked on the merged result.

### `VehicleRead`
`id` (UUID), the fields above, `connection_status` (`CONNECTED|DISCONNECTED|ERROR`, server-managed,
initially `DISCONNECTED`), `is_active` (bool), `created_at`, `updated_at`. `owner_id` is not exposed.

### `VehicleList`
`{"items": [VehicleRead], "total": int, "limit": int, "offset": int}`, newest first.

### Active vehicle
`ActiveVehicle` = `{"vehicle": VehicleRead | null}` — the authenticated principal's active vehicle
(`null` when none is selected). No request body and no owner/user id is accepted: the server
derives ownership from the principal. `activate` makes the vehicle active and clears the
principal's previous active vehicle in the **same transaction**, under a per-user row lock
(`UPDATE users … WHERE id = principal`) so concurrent activations are serialised; the partial unique
index `uq_vehicles_owner_active` guarantees at most one active vehicle per owner. Both calls are
idempotent. Other users' vehicles ⇒ 404.

### Deletion policy (owner decision, Task 5)
Action history is **never** deleted together with a vehicle. A vehicle that has **any** action
history (`PENDING`, `SUCCESS`, `FAILED`, `REJECTED`) is not physically deleted: `DELETE` answers
**409** with `"This vehicle has action history and cannot be deleted. Deactivate it instead
(POST /api/vehicles/{id}/deactivate)."` Only a vehicle without history can be deleted (204).
Note: "deactivate" means "not the active vehicle"; the profile stays in the list. A separate
archived/retired state would need a new migration (not done).

## Vehicle control (authenticated, SIMULATOR only)

Flow: principal → ownership (404) → `PENDING` record → **SafetyPolicy** → adapter
→ read-back verification → `SUCCESS` / `FAILED` / `REJECTED`. The router never calls
an adapter directly. Real vehicles are never controlled.

| Method | Path | Success | Errors |
|---|---|---|---|
| GET | `/api/vehicles/{id}/status` | 200 `VehicleStatusResponse` | 401, 404, 422, 503 |
| POST | `/api/vehicles/{id}/connect` | 200 `VehicleRead` | 401, 404, 422, 503 |
| POST | `/api/vehicles/{id}/disconnect` | 200 `VehicleRead` | 401, 404, 422, 503 |
| POST | `/api/vehicles/{id}/simulator/mode` | 200 `VehicleStatusResponse` — body `{"mode": "PARKED" \| "DRIVING"}` (SIMULATOR only) | 401, 404, 409 (tank empty), 422, 503 |
| POST | `/api/vehicles/{id}/actions` | 201 `ActionRead` (`SUCCESS`) | 401, 404, 422 (body invalid, or `REJECTED`), 500/503 (`FAILED`) |
| GET | `/api/vehicles/{id}/actions` | 200 `ActionList` | 401, 404, 422, 503 |
| GET | `/api/vehicles/{id}/actions/{action_id}` | 200 `ActionRead` | 401, 404, 422, 503 |

- One simulator per vehicle profile, in memory (state resets on backend restart).
  Its initial connection is the vehicle's `connection_status` (new vehicles: `DISCONNECTED`);
  connect/disconnect persist it. EV profiles report `fuel_level_pct`, `engine_rpm`,
  `engine_temp_c` as `NOT_SUPPORTED` (not modelled — no invented values).

### `ActionRequest` (unknown fields ⇒ 422, not recorded)

```json
{ "action": "CLIMATE_SET_TEMPERATURE", "parameters": { "temperature_c": 22.5 } }
```

`action`: `^[A-Z][A-Z0-9_]{0,63}$`; `parameters`: object, ≤ 10 keys. `user_id`, `owner_id`,
`status`, `result`, `adapter_type`, `completed_at`… are rejected — the server decides them.

| action | parameters | rule |
|---|---|---|
| `CLIMATE_ON` / `CLIMATE_OFF` | – | |
| `CLIMATE_SET_TEMPERATURE` | `temperature_c` number | 16–30 °C, multiple of 0.5 |
| `CLIMATE_GET_STATUS` | – | read-only |
| `MEDIA_SET_VOLUME` | `volume` integer | 0–100 |
| `MEDIA_VOLUME_UP` / `MEDIA_VOLUME_DOWN` | `step` integer, default 5 | 1–20; result must stay within 0–100 |
| `MEDIA_MUTE` / `MEDIA_UNMUTE` | – | |

Strict types: booleans are not numbers, strings are not numbers, `NaN`/`Infinity` rejected.
Out-of-range values are **rejected, never clamped**. Brake/throttle/steering/engine/airbag/…
(`SAFETY_CRITICAL_FORBIDDEN`) are always rejected.

### Outcomes

| HTTP | `status` | `result` |
|---|---|---|
| 201 | `SUCCESS` | `{"state": {"climate_power", "climate_target_c", "media_volume", "media_muted"}}` (read back from adapter) |
| 422 | `REJECTED` | `{"reason_code", "message"}` — `ACTION_NOT_ALLOWED`, `SAFETY_CRITICAL_FORBIDDEN`, `ADAPTER_NOT_SUPPORTED`, `UNKNOWN_PARAMETER`, `MISSING_PARAMETER`, `INVALID_PARAMETER_TYPE`, `OUT_OF_RANGE` |
| 503 | `FAILED` | `ADAPTER_UNAVAILABLE`, `ADAPTER_COMMAND_FAILED`, `VERIFICATION_FAILED` |
| 500 | `FAILED` | `INTERNAL_ERROR` (generic message) |

Non-201 outcome body: `{"detail": "...", "correlation_id": "...", "action": ActionRead}`.
A request for a vehicle that is missing or not owned answers 404 and records nothing.
If the database fails: 503 `Database unavailable`; nothing is executed, or (if the result
could not be saved) the simulator change is reverted and the record stays `PENDING`.
`PENDING` records older than 30 s are reconciled to `FAILED` / `STALE_PENDING`.

### `ActionRead`
`id`, `vehicle_id`, `action`, `parameters` (sanitized: allowlisted keys with finite numbers/booleans
only; other values become `"<str>"`, `"<non-finite>"`…, unknown keys are only counted as
`_unknown_parameters`), `adapter_type`, `status`, `result`, `correlation_id`
(= the request's `X-Correlation-ID`), `created_at`, `completed_at` (UTC).

### `GET /api/vehicles/{id}/actions`
Query: `limit` 1–100 (20), `offset` ≥ 0, `status` (`PENDING|SUCCESS|FAILED|REJECTED`),
`since` (inclusive), `until` (exclusive) ISO-8601. Newest first.

## Reminders — `/api/reminders` (authenticated)

In-app only (no SMS / e-mail / push). Scoped to the principal: another user's reminder ⇒ **404**,
like a missing one. Unknown body fields (incl. `owner_id`, `user_id`, `id`, `completed_at`) ⇒ 422.

| Method | Path | Success | Errors |
|---|---|---|---|
| POST | `/api/reminders` | 201 `ReminderRead` | 401, 422, 503 |
| GET | `/api/reminders` | 200 `ReminderList` | 401, 422, 503 |
| GET | `/api/reminders/{id}` | 200 `ReminderRead` | 401, 404, 422 (bad UUID), 503 |
| PATCH | `/api/reminders/{id}` | 200 `ReminderRead` | 401, 404, 422, 503 |
| POST | `/api/reminders/{id}/complete` | 200 `ReminderRead` | 401, 404, 409 (cancelled), 422, 503 |
| DELETE | `/api/reminders/{id}?confirm=true` | 204 | 400 (no `confirm=true`), 401, 404, 422, 503 |

### `ReminderCreate`
| Field | Type | Rules |
|---|---|---|
| title | string | required, trimmed, 1–200 |
| description | string \| null | trimmed, ≤ 2000; empty ⇒ null |
| reminder_type | `GENERAL` `MAINTENANCE` `FUEL_CHARGE` `APPOINTMENT` `DOCUMENT` | default `GENERAL` |
| remind_at | ISO 8601 **with offset** (e.g. `2026-12-15T08:00:00+07:00`) | naive ⇒ 422; not in the past (60 s tolerance); ≤ 10 years ahead. Stored and returned in UTC (`Z`). |
| vehicle_id | UUID \| null | must be one of the caller's vehicles, else 422 `vehicle_id: vehicle not found` |

### `ReminderUpdate`
Same fields, all optional, plus `status` ∈ `PENDING` (reopen) | `CANCELLED`. `status: COMPLETED`
⇒ 422 (use `/complete`). `null` for `title`, `reminder_type`, `remind_at`, `status` ⇒ 422; empty
body ⇒ 422. A new `remind_at` must be in the future when the reminder is (or becomes) `PENDING`.
Changing `status` clears `completed_at`.

### Status rules
`PENDING → COMPLETED` (`/complete`, sets `completed_at`; repeating it returns the same record),
`PENDING ↔ CANCELLED`, `COMPLETED → PENDING` (PATCH). Completing a `CANCELLED` reminder ⇒ 409.

### `ReminderRead`
All fields above plus `id`, `status`, `completed_at`, `created_at`, `updated_at` (UTC) and
`is_overdue` (server-computed: `PENDING` and `remind_at` < now). `owner_id` is not exposed.

### `GET /api/reminders`
Query: `status`, `reminder_type`, `vehicle_id`, `due` (`overdue` = PENDING and past;
`upcoming` = PENDING within the next 24 h), `limit` 1–100 (50), `offset` ≥ 0. Sorted by
`remind_at` ascending. Response `{"items", "total", "limit", "offset"}`.
