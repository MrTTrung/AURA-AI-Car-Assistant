import { useCallback, useEffect, useState } from 'react'
import { ApiError, api } from '../../services/api'
import { FUEL_TYPES, type VehicleCreate, type VehicleProfile } from '../../types/profile'
import { VehicleControlPanel } from './VehicleControlPanel'
import { VehicleForm } from './VehicleForm'

type Mode =
  | { kind: 'list' }
  | { kind: 'create' }
  | { kind: 'edit'; vehicle: VehicleProfile }
  | { kind: 'control'; vehicle: VehicleProfile }

const CONNECTION_TEXT = { CONNECTED: 'Đã kết nối', DISCONNECTED: 'Chưa kết nối', ERROR: 'Lỗi' } as const

function explainError(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.status === 401)
      return 'Chưa xác thực. Ở môi trường dev, bật AURA_DEV_PRINCIPAL_ENABLED=true trong backend/.env rồi khởi động lại backend.'
    if (err.status === 503) return 'Cơ sở dữ liệu chưa sẵn sàng. Kiểm tra AURA_DATABASE_URL và chạy migration.'
    if (err.status === 404) return 'Không tìm thấy xe (có thể đã bị xóa).'
    return err.message
  }
  return err instanceof Error ? err.message : 'Lỗi không xác định'
}

/** A 409 on delete means the vehicle has action history: explain the keep-history policy. */
async function deleteVehicle(id: string): Promise<void> {
  try {
    await api.deleteVehicle(id)
  } catch (err) {
    if (err instanceof ApiError && err.status === 409) throw new ApiError(HAS_HISTORY_TEXT, 409, err.correlationId)
    throw err
  }
}

const fuelLabel = (v: VehicleProfile) => FUEL_TYPES.find((f) => f.value === v.fuel_type)?.label ?? v.fuel_type

function describe(v: VehicleProfile): string {
  return [v.make, v.model, v.year].filter((x) => x !== null && x !== '').join(' · ') || 'Chưa có thông tin hãng/dòng xe'
}

const HAS_HISTORY_TEXT =
  'Xe này đã có lịch sử hành động nên không thể xóa — lịch sử được giữ lại để đối soát. Để ngừng sử dụng xe, chọn “Bỏ chọn hoạt động”.'

interface Props {
  /** Called after the backend confirmed a change of the active vehicle. */
  onActiveChange?: () => void
}

export function VehiclesPage({ onActiveChange }: Props = {}) {
  const [vehicles, setVehicles] = useState<VehicleProfile[] | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [mode, setMode] = useState<Mode>({ kind: 'list' })
  const [busy, setBusy] = useState(false)
  const [actionError, setActionError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [confirmDelete, setConfirmDelete] = useState<string | null>(null)

  const load = useCallback(async () => {
    try {
      const list = await api.listVehicles()
      setVehicles(list.items)
      setLoadError(null)
    } catch (err) {
      setVehicles(null)
      setLoadError(explainError(err))
    }
  }, [])

  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect -- state is set after the awaited request
    void load()
  }, [load])

  async function run(action: () => Promise<unknown>, success: string, activeChanged = false) {
    setBusy(true)
    setActionError(null)
    setNotice(null)
    try {
      await action()
      // Report success only after the backend confirmed it.
      setNotice(success)
      setMode({ kind: 'list' })
      setConfirmDelete(null)
      if (activeChanged) onActiveChange?.()
      await load()
    } catch (err) {
      setActionError(explainError(err))
    } finally {
      setBusy(false)
    }
  }

  const save = (payload: VehicleCreate) =>
    mode.kind === 'edit'
      ? run(() => api.updateVehicle(mode.vehicle.id, payload), 'Đã lưu thay đổi hồ sơ xe.')
      : run(() => api.createVehicle(payload), 'Đã thêm xe mới.')

  return (
    <div className="vehicles">
      <div className="page-head">
        <h1>Quản lý xe</h1>
        {mode.kind === 'list' && (
          <button type="button" className="btn-primary" onClick={() => { setNotice(null); setActionError(null); setMode({ kind: 'create' }) }} disabled={!!loadError}>
            Thêm xe
          </button>
        )}
      </div>

      {notice && (
        <p className="notice" role="status">
          {notice}
        </p>
      )}
      {actionError && (
        <div className="alert" role="alert">
          {actionError}
        </div>
      )}

      {mode.kind === 'control' && (
        <VehicleControlPanel
          key={mode.vehicle.id}
          vehicle={mode.vehicle}
          onClose={() => {
            setMode({ kind: 'list' })
            void load() // connection status may have changed
          }}
        />
      )}

      {(mode.kind === 'create' || mode.kind === 'edit') && (
        <VehicleForm
          key={mode.kind === 'edit' ? mode.vehicle.id : 'new'}
          vehicle={mode.kind === 'edit' ? mode.vehicle : undefined}
          busy={busy}
          onSubmit={save}
          onCancel={() => { setActionError(null); setMode({ kind: 'list' }) }}
        />
      )}

      {loadError && (
        <div className="alert" role="alert">
          <strong>Không tải được danh sách xe.</strong> {loadError}{' '}
          <button type="button" className="btn-ghost" onClick={() => void load()}>
            Thử lại
          </button>
        </div>
      )}
      {!loadError && vehicles === null && <p className="muted">Đang tải danh sách xe…</p>}
      {vehicles?.length === 0 && mode.kind === 'list' && (
        <p className="muted">Chưa có xe nào. Chọn “Thêm xe” để tạo hồ sơ xe đầu tiên.</p>
      )}

      {vehicles && vehicles.length > 0 && (
        <ul className="vehicle-list" aria-label="Danh sách xe">
          {vehicles.map((v) => (
            <li key={v.id} className={v.is_active ? 'card vehicle-item is-active' : 'card vehicle-item'} aria-current={v.is_active ? 'true' : undefined}>
              <div className="vehicle-main">
                <strong className="vehicle-name">{v.display_name}</strong>
                <span className="muted">{describe(v)}</span>
                <span className="muted">
                  {fuelLabel(v)}
                  {v.tank_capacity_l !== null && ` · Bình ${v.tank_capacity_l} L`}
                  {v.battery_capacity_kwh !== null && ` · Pin ${v.battery_capacity_kwh} kWh`}
                </span>
              </div>
              <div className="vehicle-meta">
                {v.is_active && (
                  <span className="badge badge-active" data-testid="active-badge">
                    Đang hoạt động
                  </span>
                )}
                <span className="badge badge-sim">{v.adapter_type}</span>
                <span className="muted">{CONNECTION_TEXT[v.connection_status]}</span>
              </div>
              {confirmDelete === v.id ? (
                <div className="confirm" role="group" aria-label={`Xác nhận xóa ${v.display_name}`}>
                  <span>Xóa xe “{v.display_name}”? Không thể hoàn tác. Xe đã có lịch sử hành động sẽ không bị xóa.</span>
                  <button type="button" className="btn-danger" disabled={busy} onClick={() => run(() => deleteVehicle(v.id), `Đã xóa xe “${v.display_name}”.`, v.is_active)}>
                    Xác nhận xóa
                  </button>
                  <button type="button" className="btn-ghost" disabled={busy} onClick={() => setConfirmDelete(null)}>
                    Giữ lại
                  </button>
                </div>
              ) : (
                <div className="btn-row">
                  {v.is_active ? (
                    <button type="button" disabled={busy || mode.kind !== 'list'} onClick={() => run(() => api.deactivateVehicle(v.id), `Đã bỏ chọn “${v.display_name}”. Hiện không có xe đang hoạt động.`, true)}>
                      Bỏ chọn hoạt động
                    </button>
                  ) : (
                    <button type="button" disabled={busy || mode.kind !== 'list'} onClick={() => run(() => api.activateVehicle(v.id), `Đã chọn “${v.display_name}” làm xe hoạt động.`, true)}>
                      Chọn làm xe hoạt động
                    </button>
                  )}
                  <button type="button" className="btn-primary" disabled={busy || mode.kind !== 'list'} onClick={() => { setNotice(null); setMode({ kind: 'control', vehicle: v }) }}>
                    Điều khiển
                  </button>
                  <button type="button" disabled={busy || mode.kind !== 'list'} onClick={() => { setNotice(null); setMode({ kind: 'edit', vehicle: v }) }}>
                    Sửa
                  </button>
                  <button type="button" disabled={busy || mode.kind !== 'list'} onClick={() => { setNotice(null); setConfirmDelete(v.id) }}>
                    Xóa
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
