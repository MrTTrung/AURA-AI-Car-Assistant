// Display helpers for vehicle action history (shared by the Vehicle screen and the Dashboard).
import type { ActionStatus, ActionType, VehicleAction } from '../types/action'

const ACTION_LABEL: Record<ActionType, string> = {
  CLIMATE_ON: 'Bật điều hòa',
  CLIMATE_OFF: 'Tắt điều hòa',
  CLIMATE_SET_TEMPERATURE: 'Đặt nhiệt độ',
  CLIMATE_GET_STATUS: 'Kiểm tra điều hòa',
  MEDIA_VOLUME_UP: 'Tăng âm lượng',
  MEDIA_VOLUME_DOWN: 'Giảm âm lượng',
  MEDIA_SET_VOLUME: 'Đặt âm lượng',
  MEDIA_MUTE: 'Tắt tiếng',
  MEDIA_UNMUTE: 'Bật tiếng',
}

export const STATUS_LABEL: Record<ActionStatus, string> = {
  PENDING: 'Đang xử lý',
  SUCCESS: 'Thành công',
  FAILED: 'Thất bại',
  REJECTED: 'Bị từ chối',
}

const REASON_LABEL: Record<string, string> = {
  OUT_OF_RANGE: 'Giá trị ngoài giới hạn an toàn',
  INVALID_PARAMETER_TYPE: 'Tham số sai kiểu',
  MISSING_PARAMETER: 'Thiếu tham số',
  UNKNOWN_PARAMETER: 'Tham số không hợp lệ',
  ACTION_NOT_ALLOWED: 'Hành động không được phép',
  SAFETY_CRITICAL_FORBIDDEN: 'Điều khiển an toàn không được hỗ trợ',
  ADAPTER_NOT_SUPPORTED: 'Adapter không hỗ trợ điều khiển',
  ADAPTER_UNAVAILABLE: 'Xe chưa kết nối',
  ADAPTER_COMMAND_FAILED: 'Adapter không thực hiện được lệnh',
  VERIFICATION_FAILED: 'Không xác nhận được kết quả',
  STALE_PENDING: 'Không xác nhận được kết quả (quá thời gian)',
  INTERNAL_ERROR: 'Lỗi hệ thống',
}

export const actionLabel = (action: string) => ACTION_LABEL[action as ActionType] ?? action

export function describeOutcome(a: VehicleAction): string {
  if (a.status === 'SUCCESS' && a.result?.state) {
    const s = a.result.state
    if (a.action.startsWith('CLIMATE'))
      return `Điều hòa ${s.climate_power ? 'bật' : 'tắt'} · ${s.climate_target_c} °C`
    return `Âm lượng ${s.media_volume}${s.media_muted ? ' (tắt tiếng)' : ''}`
  }
  if (a.status === 'PENDING') return 'Đang chờ xác nhận từ adapter'
  const code = a.result?.reason_code
  return (code && REASON_LABEL[code]) || a.result?.message || '—'
}
