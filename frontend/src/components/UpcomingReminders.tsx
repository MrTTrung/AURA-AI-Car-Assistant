import { usePolling } from '../hooks/usePolling'
import { api } from '../services/api'
import { REMINDER_TYPES, type Reminder } from '../types/reminder'
import { formatDateTime, vnDateKey } from '../utils/datetime'

export const UPCOMING_LIMIT = 5
const POLL_MS = 30_000

type Due = 'overdue' | 'today' | 'soon'
const DUE_LABEL: Record<Due, string> = { overdue: 'Quá hạn', today: 'Hôm nay', soon: 'Sắp đến hạn' }

interface Upcoming {
  items: Reminder[]
  vehicleNames: Map<string, string> | null
  fetchedAt: number
}

/** PENDING reminders, soonest first (overdue ones come first). Vehicle names are optional. */
async function fetchUpcoming(): Promise<Upcoming> {
  const [reminders, vehicles] = await Promise.allSettled([
    api.listReminders({ status: 'PENDING' }, UPCOMING_LIMIT),
    api.listVehicles(),
  ])
  if (reminders.status === 'rejected') throw reminders.reason
  const items = [...reminders.value.items]
    .filter((r) => r.status === 'PENDING')
    .sort((a, b) => new Date(a.remind_at).getTime() - new Date(b.remind_at).getTime())
    .slice(0, UPCOMING_LIMIT)
  const vehicleNames =
    vehicles.status === 'fulfilled' ? new Map(vehicles.value.items.map((v) => [v.id, v.display_name])) : null
  return { items, vehicleNames, fetchedAt: Date.now() }
}

function dueOf(r: Reminder, now: number): Due {
  if (r.is_overdue || new Date(r.remind_at).getTime() < now) return 'overdue'
  return vnDateKey(r.remind_at) === vnDateKey(now) ? 'today' : 'soon'
}

const typeLabel = (r: Reminder) => REMINDER_TYPES.find((t) => t.value === r.reminder_type)?.label ?? r.reminder_type

interface Props {
  onViewAll: () => void
  onOpen: (reminderId: string) => void
}

/** Dashboard card: next PENDING reminders. Polls the real API; drops data on error. */
export function UpcomingReminders({ onViewAll, onOpen }: Props) {
  const upcoming = usePolling(fetchUpcoming, POLL_MS)
  const data = upcoming.data

  return (
    <section className="card upcoming" aria-labelledby="upcoming-title">
      <div className="upcoming-head">
        <h2 id="upcoming-title" className="card-title">
          Nhắc nhở sắp tới
        </h2>
        <button type="button" className="btn-ghost" onClick={onViewAll}>
          Xem tất cả
        </button>
      </div>

      {upcoming.error && (
        <div className="alert" role="alert">
          Không tải được nhắc nhở: {upcoming.error}{' '}
          <button type="button" className="btn-ghost" onClick={() => void upcoming.refresh()}>
            Thử lại
          </button>
        </div>
      )}
      {upcoming.loading && !data && !upcoming.error && <p className="muted">Đang tải nhắc nhở…</p>}
      {data?.items.length === 0 && <p className="muted">Không có nhắc nhở nào đang chờ.</p>}

      {data && data.items.length > 0 && (
        <ol className="upcoming-list" aria-label="Nhắc nhở đang chờ">
          {data.items.map((r) => {
            const due = dueOf(r, data.fetchedAt)
            const vehicle = r.vehicle_id ? data.vehicleNames?.get(r.vehicle_id) : undefined
            return (
              <li key={r.id}>
                <button
                  type="button"
                  className={`upcoming-item due-${due}`}
                  aria-label={`Mở nhắc nhở ${r.title}`}
                  onClick={() => onOpen(r.id)}
                >
                  <span className={`badge badge-due-${due}`}>{DUE_LABEL[due]}</span>
                  <strong className="upcoming-title">{r.title}</strong>
                  <span className="muted upcoming-meta">
                    <time dateTime={r.remind_at}>{formatDateTime(r.remind_at)}</time> · {typeLabel(r)}
                    {vehicle && ` · ${vehicle}`}
                  </span>
                </button>
              </li>
            )
          })}
        </ol>
      )}
    </section>
  )
}
