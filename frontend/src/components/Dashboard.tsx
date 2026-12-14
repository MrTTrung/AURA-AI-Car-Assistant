import { useCallback, type ReactNode } from 'react'
import { usePolling } from '../hooks/usePolling'
import { api } from '../services/api'
import type { ActiveVehicle, VehicleProfile } from '../types/profile'
import type { VehicleStatus } from '../types/vehicle'
import { AssistantCard } from './AssistantCard'
import { ComfortCard } from './ComfortCard'
import { ConnectionCard } from './ConnectionCard'
import { MetricTile } from './MetricTile'
import { SimulatedBanner } from './SourceBadge'
import { SimulatorControls } from './SimulatorControls'
import { SpeedGauge } from './SpeedGauge'
import { ActionHistoryList } from './vehicles/ActionHistoryList'

const STATUS_POLL_MS = 1000
const HISTORY_POLL_MS = 5000
const HISTORY_LIMIT = 5

interface Props {
  active: ActiveVehicle | null
  activeError: string | null
  activeLoading: boolean
  onOpenVehicles: () => void
  /** Upcoming-reminders card; shown whatever the vehicle state is. */
  reminders?: ReactNode
}

/** Dashboard of the vehicle the backend reports as active. No demo data is ever shown in its place. */
export function Dashboard({ active, activeError, activeLoading, onOpenVehicles, reminders }: Props) {
  if (activeError) {
    return (
      <div className="dashboard">
        <div className="alert" role="alert">
          <strong>Không xác định được xe đang hoạt động.</strong> {activeError}. Hệ thống sẽ tự thử lại.
        </div>
        {reminders}
      </div>
    )
  }
  if (!active) {
    return (
      <div className="dashboard">
        {activeLoading && <p className="muted">Đang tải xe đang hoạt động…</p>}
        {reminders}
      </div>
    )
  }
  if (!active.vehicle) {
    return (
      <div className="dashboard">
        <section className="card empty-state" aria-labelledby="empty-title">
          <h2 id="empty-title" className="card-title">Chưa chọn xe đang hoạt động</h2>
          <p>
            Bảng điều khiển chỉ hiển thị dữ liệu của xe bạn chọn. Vào màn hình “Xe”, thêm hồ sơ xe (nếu chưa có) rồi chọn
            “Chọn làm xe hoạt động”.
          </p>
          <button type="button" className="btn-primary" onClick={onOpenVehicles}>
            Đi tới màn hình Xe
          </button>
        </section>
        {reminders}
      </div>
    )
  }
  // Keyed by id: switching vehicles remounts and never shows the previous vehicle's data.
  return <ActiveVehicleDashboard key={active.vehicle.id} vehicle={active.vehicle} reminders={reminders} />
}

function describe(v: VehicleProfile): string {
  return [v.make, v.model, v.year].filter((x) => x !== null && x !== '').join(' · ') || 'Chưa có thông tin hãng/dòng xe'
}

function ActiveVehicleDashboard({ vehicle, reminders }: { vehicle: VehicleProfile; reminders?: ReactNode }) {
  const fetchStatus = useCallback(() => api.vehicleStatus(vehicle.id), [vehicle.id])
  const fetchHistory = useCallback(() => api.listActions(vehicle.id, HISTORY_LIMIT), [vehicle.id])
  const status = usePolling(fetchStatus, STATUS_POLL_MS)
  const history = usePolling(fetchHistory, HISTORY_POLL_MS)
  const s = status.data

  const onSimulatorChanged = (next?: VehicleStatus) => {
    if (next) status.setData(next)
    else void status.refresh()
  }

  return (
    <div className="dashboard">
      <section className="card active-vehicle" aria-label="Xe đang hoạt động">
        <div>
          <h1 className="active-name" data-testid="active-vehicle-name">
            {vehicle.display_name}
          </h1>
          <span className="muted">{describe(vehicle)}</span>
        </div>
        <span className="badge badge-sim">{vehicle.adapter_type}</span>
      </section>

      {s?.is_simulated && <SimulatedBanner />}

      {status.error && (
        <div className="alert" role="alert">
          <strong>Không lấy được trạng thái xe.</strong> {status.error}. Hệ thống sẽ tự thử lại.
        </div>
      )}
      {status.loading && !s && !status.error && <p className="muted">Đang tải trạng thái xe…</p>}

      {s && (
        <div className="grid">
          <section className="card card-gauge" aria-label="Tốc độ và vòng tua">
            <SpeedGauge speed={s.fields.speed_kmh} rpm={s.fields.engine_rpm} />
          </section>

          <section className="card" aria-labelledby="energy-title">
            <h2 id="energy-title" className="card-title">Năng lượng</h2>
            <MetricTile label="Nhiên liệu" field={s.fields.fuel_level_pct} digits={1} bar warnBelow={15} testId="fuel" />
            <MetricTile label="Pin EV" field={s.fields.ev_battery_pct} bar testId="ev-battery" />
          </section>

          <section className="card" aria-labelledby="engine-title">
            <h2 id="engine-title" className="card-title">Động cơ</h2>
            <div className="metric-grid">
              <MetricTile label="Nhiệt độ máy" field={s.fields.engine_temp_c} digits={1} />
              <MetricTile label="Điện áp ắc quy" field={s.fields.battery_voltage_v} digits={1} />
              <MetricTile label="Odometer" field={s.fields.odometer_km} digits={1} />
            </div>
          </section>

          <ConnectionCard status={s} />
          <ComfortCard status={s} />
          <AssistantCard />
        </div>
      )}

      {reminders}

      <section className="card" aria-labelledby="recent-title">
        <h2 id="recent-title" className="card-title">Hành động gần đây</h2>
        {history.error && (
          <p className="error-text" role="alert">
            Không tải được lịch sử: {history.error}
          </p>
        )}
        {history.loading && !history.data && !history.error && <p className="muted">Đang tải lịch sử…</p>}
        {history.data?.items.length === 0 && <p className="muted">Chưa có hành động nào.</p>}
        {history.data && history.data.items.length > 0 && <ActionHistoryList items={history.data.items} />}
      </section>

      <SimulatorControls vehicleId={vehicle.id} status={s} onChanged={onSimulatorChanged} />
    </div>
  )
}
