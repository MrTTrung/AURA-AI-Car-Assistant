// Mirrors backend/app/modules/personal/reminder_schemas.py — keep in sync.

export type ReminderType = 'GENERAL' | 'MAINTENANCE' | 'FUEL_CHARGE' | 'APPOINTMENT' | 'DOCUMENT'
export type ReminderStatus = 'PENDING' | 'COMPLETED' | 'CANCELLED'
export type DueFilter = 'overdue' | 'upcoming'

export const REMINDER_TYPES: { value: ReminderType; label: string }[] = [
  { value: 'GENERAL', label: 'Chung' },
  { value: 'MAINTENANCE', label: 'Bảo dưỡng xe' },
  { value: 'FUEL_CHARGE', label: 'Đổ xăng / sạc' },
  { value: 'APPOINTMENT', label: 'Cuộc hẹn' },
  { value: 'DOCUMENT', label: 'Giấy tờ / đăng kiểm' },
]

export const REMINDER_STATUSES: { value: ReminderStatus; label: string }[] = [
  { value: 'PENDING', label: 'Đang chờ' },
  { value: 'COMPLETED', label: 'Đã hoàn thành' },
  { value: 'CANCELLED', label: 'Đã hủy' },
]

export interface Reminder {
  id: string
  vehicle_id: string | null
  title: string
  description: string | null
  reminder_type: ReminderType
  /** Absolute instant (UTC) from the server. */
  remind_at: string
  status: ReminderStatus
  completed_at: string | null
  created_at: string
  updated_at: string
  /** Computed by the server: PENDING and remind_at has passed. */
  is_overdue: boolean
}

export interface ReminderList {
  items: Reminder[]
  total: number
  limit: number
  offset: number
}

/** Ownership is decided by the server; never send owner/user ids. remind_at must carry an offset. */
export interface ReminderCreate {
  title: string
  description: string | null
  reminder_type: ReminderType
  remind_at: string
  vehicle_id: string | null
}

export type ReminderUpdate = Partial<ReminderCreate> & { status?: 'PENDING' | 'CANCELLED' }

export interface ReminderFilters {
  status?: ReminderStatus
  reminder_type?: ReminderType
  due?: DueFilter
}
