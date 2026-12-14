import type { VehicleStatus } from '../types/vehicle'
import { AssistantCard } from './AssistantCard'
import { ComfortCard } from './ComfortCard'
import { ConnectionCard } from './ConnectionCard'
import { MetricTile } from './MetricTile'
import { SimulatedBanner } from './SourceBadge'
import { SimulatorControls } from './SimulatorControls'
import { SpeedGauge } from './SpeedGauge'

interface Props {
  status: VehicleStatus | null
  error: string | null
  loading: boolean
  onStatus: (s: VehicleStatus) => void
}

export function Dashboard({ status, error, loading, onStatus }: Props) {
  return (
    <div className="dashboard">
      {status?.is_simulated && <SimulatedBanner />}

      {error && (
        <div className="alert" role="alert">
          <strong>Không lấy được trạng thái xe.</strong> {error}. Hệ thống sẽ tự thử lại.
        </div>
      )}
      {loading && !status && !error && <p className="muted">Đang tải trạng thái xe…</p>}

      {status && (
        <div className="grid">
          <section className="card card-gauge" aria-label="Tốc độ và vòng tua">
            <SpeedGauge speed={status.fields.speed_kmh} rpm={status.fields.engine_rpm} />
          </section>

          <section className="card" aria-labelledby="energy-title">
            <h2 id="energy-title" className="card-title">Năng lượng</h2>
            <MetricTile label="Nhiên liệu" field={status.fields.fuel_level_pct} digits={1} bar warnBelow={15} testId="fuel" />
            <MetricTile label="Pin EV" field={status.fields.ev_battery_pct} bar testId="ev-battery" />
          </section>

          <section className="card" aria-labelledby="engine-title">
            <h2 id="engine-title" className="card-title">Động cơ</h2>
            <div className="metric-grid">
              <MetricTile label="Nhiệt độ máy" field={status.fields.engine_temp_c} digits={1} />
              <MetricTile label="Điện áp ắc quy" field={status.fields.battery_voltage_v} digits={1} />
              <MetricTile label="Odometer" field={status.fields.odometer_km} digits={1} />
            </div>
          </section>

          <ConnectionCard status={status} />
          <ComfortCard status={status} />
          <AssistantCard />
        </div>
      )}

      <SimulatorControls status={status} onUpdate={onStatus} />
    </div>
  )
}
