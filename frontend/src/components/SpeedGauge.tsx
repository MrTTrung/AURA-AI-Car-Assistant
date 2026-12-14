import type { StatusField } from '../types/vehicle'
import { formatNumber, reasonText } from '../utils/format'

const MAX_SPEED = 200
const MAX_RPM = 6000
const START = 135 // degrees, gauge spans 270°
const SWEEP = 270

function polar(cx: number, cy: number, r: number, deg: number) {
  const rad = ((deg - 90) * Math.PI) / 180
  return { x: cx + r * Math.cos(rad), y: cy + r * Math.sin(rad) }
}

function arc(cx: number, cy: number, r: number, from: number, to: number): string {
  const a = polar(cx, cy, r, from)
  const b = polar(cx, cy, r, to)
  const large = to - from > 180 ? 1 : 0
  return `M ${a.x} ${a.y} A ${r} ${r} 0 ${large} 1 ${b.x} ${b.y}`
}

function ratio(field: StatusField | undefined, max: number): number | null {
  if (!field?.available || typeof field.value !== 'number') return null
  return Math.max(0, Math.min(1, field.value / max))
}

interface Props {
  speed: StatusField | undefined
  rpm: StatusField | undefined
}

export function SpeedGauge({ speed, rpm }: Props) {
  const s = ratio(speed, MAX_SPEED)
  const r = ratio(rpm, MAX_RPM)
  const available = s !== null

  return (
    <figure className="gauge" aria-label="Đồng hồ tốc độ">
      <svg viewBox="0 0 240 240" role="img" aria-hidden="true">
        <path className="gauge-track" d={arc(120, 120, 100, START, START + SWEEP)} />
        {s !== null && s > 0 && (
          <path className="gauge-speed" d={arc(120, 120, 100, START, START + SWEEP * s)} />
        )}
        <path className="gauge-track thin" d={arc(120, 120, 84, START, START + SWEEP)} />
        {r !== null && r > 0 && (
          <path className="gauge-rpm" d={arc(120, 120, 84, START, START + SWEEP * r)} />
        )}
      </svg>
      <figcaption className="gauge-center">
        <span className="gauge-value" data-testid="speed-value">
          {formatNumber(speed)}
        </span>
        <span className="gauge-unit">km/h</span>
        <span className="gauge-sub">
          {available ? `${formatNumber(rpm)} vòng/phút` : reasonText(speed)}
        </span>
      </figcaption>
    </figure>
  )
}
