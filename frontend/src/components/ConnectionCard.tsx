import type { VehicleStatus } from '../types/vehicle'
import { formatTime } from '../utils/format'
import { SourceBadge } from './SourceBadge'

const CONNECTION_TEXT = {
  CONNECTED: 'Đã kết nối',
  DISCONNECTED: 'Mất kết nối',
  ERROR: 'Lỗi adapter',
} as const

const MODE_TEXT = { PARKED: 'Đang đỗ', DRIVING: 'Đang chạy' } as const

export function ConnectionCard({ status }: { status: VehicleStatus }) {
  const updatedAt = status.fields.speed_kmh?.updated_at ?? null
  return (
    <section className="card" aria-labelledby="conn-title">
      <h2 id="conn-title" className="card-title">Kết nối xe</h2>
      <dl className="kv">
        <dt>Trạng thái</dt>
        <dd>
          <span className={`dot dot-${status.connection.toLowerCase()}`} aria-hidden="true" />
          <span data-testid="connection-state">{CONNECTION_TEXT[status.connection]}</span>
        </dd>
        <dt>Nguồn dữ liệu</dt>
        <dd>
          <SourceBadge source={status.data_source} simulated={status.is_simulated} />
        </dd>
        {status.simulator_mode && (
          <>
            <dt>Chế độ mô phỏng</dt>
            <dd>{MODE_TEXT[status.simulator_mode]}</dd>
          </>
        )}
        <dt>Cập nhật lúc</dt>
        <dd>{formatTime(updatedAt)}</dd>
      </dl>
    </section>
  )
}
