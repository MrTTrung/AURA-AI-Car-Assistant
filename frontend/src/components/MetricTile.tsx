import type { StatusField } from '../types/vehicle'
import { formatNumber, reasonText } from '../utils/format'

interface Props {
  label: string
  field: StatusField | undefined
  digits?: number
  /** Show a level bar (0–100) for percentage fields. */
  bar?: boolean
  warnBelow?: number
  testId?: string
}

export function MetricTile({ label, field, digits = 0, bar = false, warnBelow, testId }: Props) {
  const available = !!field?.available && typeof field.value === 'number'
  const value = available ? (field!.value as number) : null
  const warn = value !== null && warnBelow !== undefined && value < warnBelow

  return (
    <div className={`metric ${available ? '' : 'is-unavailable'} ${warn ? 'is-warn' : ''}`} data-testid={testId}>
      <span className="metric-label">{label}</span>
      <span className="metric-value">
        {formatNumber(field, digits)}
        {available && field?.unit && <small> {field.unit}</small>}
      </span>
      {bar && (
        <div
          className="metric-bar"
          role="meter"
          aria-label={label}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={value ?? undefined}
        >
          <div className="metric-bar-fill" style={{ width: `${value ?? 0}%` }} />
        </div>
      )}
      {!available && <span className="metric-note">{reasonText(field)}</span>}
    </div>
  )
}
