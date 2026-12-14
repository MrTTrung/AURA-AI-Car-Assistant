# AURA API — implemented endpoints (v0.1.0)

Only endpoints that exist in code are listed. OpenAPI: `GET /openapi.json`, UI at `/docs`.

Common behaviour:
- Every response carries `X-Correlation-ID`. A client may send its own (8–64 chars, `[A-Za-z0-9-]`); otherwise the server generates one.
- Errors: `{"detail": "...", "correlation_id": "..."}` for 404 / 409 / 500 / 503 and business-rule 422s;
  FastAPI's format `{"detail": [...]}` for schema validation 422s and 400/401.
  Responses never include stack traces, SQL or connection details.
- 503 `Database unavailable` when the database is not configured or unreachable.

## Authentication

The server resolves a **principal** for every protected request; clients never send a user id.
- Today: *development principal* (`AURA_DEV_PRINCIPAL_ENABLED=true`), a fixed dev user created on first use.
  Allowed **only** with `AURA_ENV=development`; any other environment refuses to start.
- Without a principal: `401 Not authenticated` + `WWW-Authenticate: Bearer`. JWT will replace the dev principal.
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
`engine_temp_c`, `odometer_km`, `climate_power`, `climate_target_c`, `media_volume`.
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
| DELETE | `/api/vehicles/{vehicle_id}?confirm=true` | 204 | 400 (no `confirm=true`), 401, 404, 422, 503 |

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
