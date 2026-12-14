import type { VehicleStatus } from '../types/vehicle'
import { formatNumber, reasonText } from '../utils/format'

/** Read-only display. Climate/media control arrives with the vehicle-action flow (safety policy). */
export function ComfortCard({ status }: { status: VehicleStatus }) {
  const power = status.fields.climate_power
  const powerText = power?.available ? (power.value ? 'Bật' : 'Tắt') : reasonText(power)
  return (
    <section className="card" aria-labelledby="comfort-title">
      <h2 id="comfort-title" className="card-title">Tiện nghi</h2>
      <dl className="kv">
        <dt>Điều hòa</dt>
        <dd>{powerText}</dd>
        <dt>Nhiệt độ cài đặt</dt>
        <dd>
          {formatNumber(status.fields.climate_target_c, 1)}
          {status.fields.climate_target_c?.available && ' °C'}
        </dd>
        <dt>Âm lượng</dt>
        <dd>{formatNumber(status.fields.media_volume)}</dd>
      </dl>
    </section>
  )
}
