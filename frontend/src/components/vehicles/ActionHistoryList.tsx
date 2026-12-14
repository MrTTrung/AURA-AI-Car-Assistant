import type { VehicleAction } from '../../types/action'
import { STATUS_LABEL, actionLabel, describeOutcome } from '../../utils/actions'
import { formatTime } from '../../utils/format'

/** Read-only list of recorded actions, exactly as stored by the backend. */
export function ActionHistoryList({ items }: { items: VehicleAction[] }) {
  return (
    <ol className="history" aria-label="Hành động gần nhất">
      {items.map((a) => (
        <li key={a.id} className="history-item">
          <span className="history-action">{actionLabel(a.action)}</span>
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
  )
}
