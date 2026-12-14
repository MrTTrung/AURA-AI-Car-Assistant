import { useCallback, useEffect, useState } from 'react'
import { ApiError, api } from '../../services/api'
import {
  TEMP_MAX_C,
  TEMP_MIN_C,
  TEMP_STEP_C,
  VOLUME_MAX,
  VOLUME_MIN,
  VOLUME_STEP,
  type ActionStatus,
  type ActionType,
  type VehicleAction,
} from '../../types/action'
import type { VehicleProfile } from '../../types/profile'
import type { StatusField, VehicleStatus } from '../../types/vehicle'
import { formatTime } from '../../utils/format'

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

const STATUS_LABEL: Record<ActionStatus, string> = {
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

const label = (action: string) => ACTION_LABEL[action as ActionType] ?? action

function describeOutcome(a: VehicleAction): string {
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

function explain(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.status === 401) return 'Chưa xác thực (bật development principal ở backend).'
    if (err.status === 503 && err.message === 'Database unavailable')
      return 'Cơ sở dữ liệu chưa sẵn sàng.'
    return err.message
  }
  return err instanceof Error ? err.message : 'Lỗi không xác định'
}

function bool(f: StatusField | undefined): boolean | null {
  return f?.available && typeof f.value === 'boolean' ? f.value : null
}
function num(f: StatusField | undefined): number | null {
  return f?.available && typeof f.value === 'number' ? f.value : null
}

interface Props {
  vehicle: VehicleProfile
  onClose: () => void
}

export function VehicleControlPanel({ vehicle, onClose }: Props) {
  const [status, setStatus] = useState<VehicleStatus | null>(null)
  const [statusError, setStatusError] = useState<string | null>(null)
  const [history, setHistory] = useState<VehicleAction[] | null>(null)
  const [historyError, setHistoryError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<{ kind: 'ok' | 'err'; text: string } | null>(null)
  const [volumeDraft, setVolumeDraft] = useState<number | null>(null)

  const refresh = useCallback(async () => {
    const [s, h] = await Promise.allSettled([
      api.vehicleStatus(vehicle.id),
      api.listActions(vehicle.id, 10),
    ])
    if (s.status === 'fulfilled') {
      setStatus(s.value)
      setStatusError(null)
    } else {
      setStatus(null) // never keep stale state on screen
      setStatusError(explain(s.reason))
    }
    if (h.status === 'fulfilled') {
      setHistory(h.value.items)
      setHistoryError(null)
    } else {
      setHistoryError(explain(h.reason))
    }
  }, [vehicle.id])

  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect -- state is set after the awaited requests
    void refresh()
  }, [refresh])

  async function run(request: () => Promise<unknown>, success: string) {
    setBusy(true)
    setMessage(null)
    try {
      await request()
      setMessage({ kind: 'ok', text: success }) // only after the backend confirmed
    } catch (err) {
      setMessage({ kind: 'err', text: explain(err) })
    } finally {
      setVolumeDraft(null)
      await refresh() // UI state always comes from the backend
      setBusy(false)
    }
  }

  const perform = (action: ActionType, parameters: Record<string, number> = {}) =>
    run(() => api.performAction(vehicle.id, action, parameters), `Đã thực hiện: ${label(action)}.`)

  const connected = status?.connection === 'CONNECTED'
  const power = bool(status?.fields.climate_power)
  const target = num(status?.fields.climate_target_c)
  const volume = num(status?.fields.media_volume)
  const muted = bool(status?.fields.media_muted)
  const controlsDisabled = busy || !connected

  function commitVolume() {
    if (volumeDraft !== null && volume !== null && volumeDraft !== volume) {
      void perform('MEDIA_SET_VOLUME', { volume: volumeDraft })
    }
  }

  return (
    <section className="control-panel" aria-labelledby="control-title" aria-busy={busy}>
      <div className="page-head">
        <h2 id="control-title" className="control-title">
          Điều khiển: {vehicle.display_name} <span className="badge badge-sim">SIMULATOR</span>
        </h2>
        <button type="button" className="btn-ghost" onClick={onClose} disabled={busy}>
          Đóng
        </button>
      </div>

      <div className="sim-banner" role="note">
        <strong>SIMULATOR</strong>
        <span>Điều khiển mô phỏng — không điều khiển xe thật. Phanh, ga, vô lăng và hệ thống an toàn không bao giờ được hỗ trợ.</span>
      </div>

      {message && (
        <p className={message.kind === 'ok' ? 'notice' : 'alert'} role={message.kind === 'ok' ? 'status' : 'alert'}>
          {message.text}
        </p>
      )}

      <div className="card connection-row">
        <span>
          Kết nối adapter:{' '}
          <strong data-testid="control-connection">
            {status ? (connected ? 'Đã kết nối' : status.connection === 'ERROR' ? 'Lỗi adapter' : 'Chưa kết nối') : '—'}
          </strong>
        </span>
        <button
          type="button"
          disabled={busy || !status}
          onClick={() =>
            connected
              ? run(() => api.disconnectVehicle(vehicle.id), 'Đã ngắt kết nối simulator.')
              : run(() => api.connectVehicle(vehicle.id), 'Đã kết nối simulator.')
          }
        >
          {connected ? 'Ngắt kết nối' : 'Kết nối'}
        </button>
      </div>

      {statusError && (
        <div className="alert" role="alert">
          Không đọc được trạng thái xe: {statusError}
        </div>
      )}
      {!status && !statusError && <p className="muted">Đang tải trạng thái…</p>}

      {status && (
        <div className="control-grid">
          <section className="card" aria-labelledby="climate-title">
            <h3 id="climate-title" className="card-title">Điều hòa</h3>
            <p className="control-value" data-testid="climate-power">
              {power === null ? '—' : power ? 'Đang bật' : 'Đang tắt'}
            </p>
            <button
              type="button"
              className={power ? '' : 'btn-primary'}
              disabled={controlsDisabled || power === null}
              onClick={() => perform(power ? 'CLIMATE_OFF' : 'CLIMATE_ON')}
            >
              {power ? 'Tắt điều hòa' : 'Bật điều hòa'}
            </button>
            <div className="stepper">
              <button
                type="button"
                aria-label="Giảm nhiệt độ"
                disabled={controlsDisabled || target === null || target - TEMP_STEP_C < TEMP_MIN_C}
                onClick={() => target !== null && perform('CLIMATE_SET_TEMPERATURE', { temperature_c: target - TEMP_STEP_C })}
              >
                −
              </button>
              <span className="control-value" data-testid="climate-target">
                {target === null ? '—' : `${target.toLocaleString('vi-VN')} °C`}
              </span>
              <button
                type="button"
                aria-label="Tăng nhiệt độ"
                disabled={controlsDisabled || target === null || target + TEMP_STEP_C > TEMP_MAX_C}
                onClick={() => target !== null && perform('CLIMATE_SET_TEMPERATURE', { temperature_c: target + TEMP_STEP_C })}
              >
                +
              </button>
            </div>
            <p className="muted">Giới hạn {TEMP_MIN_C}–{TEMP_MAX_C} °C</p>
          </section>

          <section className="card" aria-labelledby="media-title">
            <h3 id="media-title" className="card-title">Media</h3>
            <p className="control-value" data-testid="media-volume">
              {volume === null ? '—' : `Âm lượng ${volumeDraft ?? volume}`}
              {muted && <small> (tắt tiếng)</small>}
            </p>
            <input
              type="range"
              aria-label="Âm lượng"
              min={VOLUME_MIN}
              max={VOLUME_MAX}
              step={1}
              value={volumeDraft ?? volume ?? 0}
              disabled={controlsDisabled || volume === null}
              onChange={(e) => setVolumeDraft(Number(e.target.value))}
              onPointerUp={commitVolume}
              onKeyUp={commitVolume}
              onBlur={commitVolume}
            />
            <div className="stepper">
              <button
                type="button"
                aria-label="Giảm âm lượng"
                disabled={controlsDisabled || volume === null || volume <= VOLUME_MIN}
                onClick={() => volume !== null && perform('MEDIA_VOLUME_DOWN', { step: Math.min(VOLUME_STEP, volume - VOLUME_MIN) })}
              >
                −
              </button>
              <button
                type="button"
                disabled={controlsDisabled || muted === null}
                onClick={() => perform(muted ? 'MEDIA_UNMUTE' : 'MEDIA_MUTE')}
              >
                {muted ? 'Bật tiếng' : 'Tắt tiếng'}
              </button>
              <button
                type="button"
                aria-label="Tăng âm lượng"
                disabled={controlsDisabled || volume === null || volume >= VOLUME_MAX}
                onClick={() => volume !== null && perform('MEDIA_VOLUME_UP', { step: Math.min(VOLUME_STEP, VOLUME_MAX - volume) })}
              >
                +
              </button>
            </div>
          </section>
        </div>
      )}
      {status && !connected && (
        <p className="muted">Kết nối simulator để điều khiển. Khi mất kết nối, trạng thái hiển thị “—” thay vì giá trị cũ.</p>
      )}

      <section className="card" aria-labelledby="history-title">
        <h3 id="history-title" className="card-title">Lịch sử hành động</h3>
        {historyError && (
          <p className="error-text" role="alert">
            Không tải được lịch sử: {historyError}
          </p>
        )}
        {!history && !historyError && <p className="muted">Đang tải lịch sử…</p>}
        {history?.length === 0 && <p className="muted">Chưa có hành động nào.</p>}
        {history && history.length > 0 && (
          <ol className="history" aria-label="Hành động gần nhất">
            {history.map((a) => (
              <li key={a.id} className="history-item">
                <span className="history-action">{label(a.action)}</span>
                <time className="muted" dateTime={a.created_at}>
                  {formatTime(a.created_at)}
                </time>
                <span className={`status status-${a.status.toLowerCase()}`}>{STATUS_LABEL[a.status]}</span>
                <span className="muted history-outcome" title={a.result?.message}>
                  {describeOutcome(a)}
                </span>
              </li>
            ))}
          </ol>
        )}
      </section>
    </section>
  )
}
