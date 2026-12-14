// Mirrors backend/app/modules/vehicle/profile_schemas.py — keep in sync.
import type { AdapterType, ConnectionState } from './vehicle'

export type FuelType = 'GASOLINE' | 'DIESEL' | 'HYBRID' | 'PHEV' | 'EV' | 'OTHER'

export const FUEL_TYPES: { value: FuelType; label: string }[] = [
  { value: 'GASOLINE', label: 'Xăng' },
  { value: 'DIESEL', label: 'Dầu diesel' },
  { value: 'HYBRID', label: 'Hybrid' },
  { value: 'PHEV', label: 'Hybrid sạc ngoài (PHEV)' },
  { value: 'EV', label: 'Điện (EV)' },
  { value: 'OTHER', label: 'Khác' },
]

export interface VehicleProfile {
  id: string
  display_name: string
  make: string | null
  model: string | null
  year: number | null
  fuel_type: FuelType
  tank_capacity_l: number | null
  battery_capacity_kwh: number | null
  adapter_type: AdapterType
  connection_status: ConnectionState
  is_active: boolean
  created_at: string
  updated_at: string
}

export interface ActiveVehicle {
  vehicle: VehicleProfile | null
}

export interface VehicleList {
  items: VehicleProfile[]
  total: number
  limit: number
  offset: number
}

/** Ownership is decided by the server; never send owner/user ids. */
export interface VehicleCreate {
  display_name: string
  make: string | null
  model: string | null
  year: number | null
  fuel_type: FuelType
  tank_capacity_l: number | null
  battery_capacity_kwh: number | null
}

export type VehicleUpdate = Partial<VehicleCreate>
