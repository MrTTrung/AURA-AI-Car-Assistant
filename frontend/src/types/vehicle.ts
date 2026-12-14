// Mirrors backend/app/modules/vehicle/schemas.py — keep in sync.

export type AdapterType = 'SIMULATOR' | 'ANDROID' | 'OBD2' | 'OEM'
export type ConnectionState = 'CONNECTED' | 'DISCONNECTED' | 'ERROR'
export type SimulatorMode = 'PARKED' | 'DRIVING'
export type UnavailableReason = 'NOT_SUPPORTED' | 'ADAPTER_DISCONNECTED' | 'ADAPTER_ERROR'

export type FieldValue = number | boolean | string | null

export interface StatusField {
  value: FieldValue
  unit: string | null
  available: boolean
  source: AdapterType
  is_simulated: boolean
  updated_at: string | null
  reason: UnavailableReason | null
}

export type StatusFieldKey =
  | 'speed_kmh'
  | 'engine_rpm'
  | 'fuel_level_pct'
  | 'ev_battery_pct'
  | 'battery_voltage_v'
  | 'engine_temp_c'
  | 'odometer_km'
  | 'climate_power'
  | 'climate_target_c'
  | 'media_volume'
  | 'media_muted'

export interface VehicleSummary {
  display_name: string
  make: string | null
  model: string | null
  year: number | null
  fuel_type: string
  adapter_type: AdapterType
  is_simulated: boolean
}

export interface VehicleStatus {
  vehicle: VehicleSummary
  data_source: AdapterType
  is_simulated: boolean
  connection: ConnectionState
  simulator_mode: SimulatorMode | null
  generated_at: string
  fields: Record<StatusFieldKey, StatusField>
}

export type DbStatus = 'ok' | 'unavailable' | 'not_configured'

export interface HealthResponse {
  status: 'ok' | 'degraded'
  version: string
  environment: string
  time: string
  checks: { api: 'ok'; database: DbStatus }
}
