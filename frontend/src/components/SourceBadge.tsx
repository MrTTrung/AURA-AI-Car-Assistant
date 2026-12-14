import type { AdapterType } from '../types/vehicle'

export function SourceBadge({ source, simulated }: { source: AdapterType; simulated: boolean }) {
  return (
    <span
      className={`badge ${simulated ? 'badge-sim' : 'badge-real'}`}
      title={simulated ? 'Dữ liệu mô phỏng, không phải dữ liệu xe thật' : `Nguồn dữ liệu: ${source}`}
    >
      {source}
    </span>
  )
}

export function SimulatedBanner() {
  return (
    <div className="sim-banner" role="note">
      <strong>SIMULATOR</strong>
      <span>Toàn bộ số liệu xe trên màn hình này là dữ liệu mô phỏng — không phải dữ liệu xe thật.</span>
    </div>
  )
}
