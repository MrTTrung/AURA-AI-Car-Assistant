// Mirrors backend/app/modules/vehicle/action_schemas.py and safety.py — keep in sync.
import type { AdapterType } from './vehicle'

export type ActionType =
  | 'CLIMATE_ON'
  | 'CLIMATE_OFF'
  | 'CLIMATE_SET_TEMPERATURE'
  | 'CLIMATE_GET_STATUS'
  | 'MEDIA_VOLUME_UP'
  | 'MEDIA_VOLUME_DOWN'
  | 'MEDIA_SET_VOLUME'
  | 'MEDIA_MUTE'
  | 'MEDIA_UNMUTE'

export type ActionStatus = 'PENDING' | 'SUCCESS' | 'FAILED' | 'REJECTED'

export interface ActionResult {
  state?: {
    climate_power: boolean
    climate_target_c: number
    media_volume: number
    media_muted: boolean
  }
  reason_code?: string
  message?: string
}

export interface VehicleAction {
  id: string
  vehicle_id: string
  action: string
  parameters: Record<string, unknown>
  adapter_type: AdapterType
  status: ActionStatus
  result: ActionResult | null
  correlation_id: string
  created_at: string
  completed_at: string | null
}

export interface ActionList {
  items: VehicleAction[]
  total: number
  limit: number
  offset: number
}

// SafetyPolicy limits (backend is authoritative; UI only avoids obviously invalid requests).
export const TEMP_MIN_C = 16
export const TEMP_MAX_C = 30
export const TEMP_STEP_C = 0.5
export const VOLUME_MIN = 0
export const VOLUME_MAX = 100
export const VOLUME_STEP = 5
