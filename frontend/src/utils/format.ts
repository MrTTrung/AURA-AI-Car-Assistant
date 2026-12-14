import type { StatusField, UnavailableReason } from '../types/vehicle'

export const UNAVAILABLE_TEXT = '—'

const REASON_TEXT: Record<UnavailableReason, string> = {
  NOT_SUPPORTED: 'Xe không hỗ trợ',
  ADAPTER_DISCONNECTED: 'Mất kết nối',
  ADAPTER_ERROR: 'Lỗi adapter',
}

export function reasonText(field: StatusField | undefined): string {
  if (!field) return 'Không có dữ liệu'
  return field.reason ? REASON_TEXT[field.reason] : 'Không khả dụng'
}

/** Format a numeric field; never invents a value when unavailable. */
export function formatNumber(field: StatusField | undefined, digits = 0): string {
  if (!field || !field.available || typeof field.value !== 'number') return UNAVAILABLE_TEXT
  return field.value.toLocaleString('vi-VN', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })
}

export function formatTime(iso: string | null | undefined): string {
  if (!iso) return UNAVAILABLE_TEXT
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return UNAVAILABLE_TEXT
  return d.toLocaleTimeString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', hour12: false })
}
