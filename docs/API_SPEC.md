# AURA API — implemented endpoints (v0.1.0)

Only endpoints that exist in code are listed. OpenAPI: `GET /openapi.json`, UI at `/docs`.

Common behaviour:
- Every response carries `X-Correlation-ID`. A client may send its own (8–64 chars, `[A-Za-z0-9-]`); otherwise the server generates one.
- Errors use FastAPI's format: `{"detail": "..."}` (422 validation errors: `detail` is a list).
- No authentication yet (decision pending). Simulator endpoints are dev/demo only and hold no personal data.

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
