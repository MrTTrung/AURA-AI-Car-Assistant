import type { StatusField, StatusFieldKey, VehicleStatus } from '../types/vehicle'
import type { VehicleProfile } from '../types/profile'

const UNITS: Record<StatusFieldKey, string | null> = {
  speed_kmh: 'km/h',
  engine_rpm: 'rpm',
  fuel_level_pct: '%',
  ev_battery_pct: '%',
  battery_voltage_v: 'V',
  engine_temp_c: '°C',
  odometer_km: 'km',
  climate_power: null,
  climate_target_c: '°C',
  media_volume: null,
  media_muted: null,
}

const VALUES: Record<StatusFieldKey, number | boolean | null> = {
  speed_kmh: 42.4,
  engine_rpm: 2072,
  fuel_level_pct: 61.5,
  ev_battery_pct: null,
  battery_voltage_v: 14.2,
  engine_temp_c: 70.3,
  odometer_km: 12001.2,
  climate_power: false,
  climate_target_c: 24,
  media_volume: 10,
  media_muted: false,
}

export function makeStatus(connection: VehicleStatus['connection'] = 'CONNECTED'): VehicleStatus {
  const now = '2026-12-14T08:00:00Z'
  const fields = {} as Record<StatusFieldKey, StatusField>
  for (const key of Object.keys(UNITS) as StatusFieldKey[]) {
    const supported = key !== 'ev_battery_pct'
    const available = connection === 'CONNECTED' && supported
    fields[key] = {
      value: available ? VALUES[key] : null,
      unit: UNITS[key],
      available,
      source: 'SIMULATOR',
      is_simulated: true,
      updated_at: available ? now : null,
      reason: available
        ? null
        : connection === 'DISCONNECTED'
          ? 'ADAPTER_DISCONNECTED'
          : connection === 'ERROR'
            ? 'ADAPTER_ERROR'
            : 'NOT_SUPPORTED',
    }
  }
  return {
    vehicle: {
      display_name: 'AURA Simulator Sedan',
      make: 'AURA',
      model: 'Simulator Sedan',
      year: 2026,
      fuel_type: 'GASOLINE',
      adapter_type: 'SIMULATOR',
      is_simulated: true,
    },
    data_source: 'SIMULATOR',
    is_simulated: true,
    connection,
    simulator_mode: 'DRIVING',
    generated_at: now,
    fields,
  }
}

export const HEALTH_OK = {
  status: 'degraded',
  version: '0.1.0',
  environment: 'test',
  time: '2026-12-14T08:00:00Z',
  checks: { api: 'ok', database: 'not_configured' },
}

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

export function makeProfile(overrides: Partial<VehicleProfile> = {}): VehicleProfile {
  return {
    id: '11111111-1111-4111-8111-111111111111',
    display_name: 'Xe gia đình',
    make: 'Toyota',
    model: 'Vios',
    year: 2022,
    fuel_type: 'GASOLINE',
    tank_capacity_l: 42,
    battery_capacity_kwh: null,
    adapter_type: 'SIMULATOR',
    connection_status: 'CONNECTED',
    is_active: true,
    created_at: '2026-12-14T08:00:00Z',
    updated_at: '2026-12-14T08:00:00Z',
    ...overrides,
  }
}
