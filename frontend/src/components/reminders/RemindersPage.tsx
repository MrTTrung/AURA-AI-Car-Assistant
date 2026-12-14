import { useCallback, useEffect, useState } from 'react'
import { ApiError, api } from '../../services/api'
import type { VehicleProfile } from '../../types/profile'
import {
  REMINDER_STATUSES,
  REMINDER_TYPES,
  type DueFilter,
  type Reminder,
  type ReminderCreate,
  type ReminderFilters,
  type ReminderStatus,
  type ReminderType,
  type ReminderUpdate,
} from '../../types/reminder'
import { formatDateTime } from '../../utils/datetime'
import { ReminderForm } from './ReminderForm'

const UPCOMING_MS = 24 * 60 * 60 * 1000

type Mode = { kind: 'list' } | { kind: 'create' } | { kind: 'edit'; reminder: Reminder }

function explainError(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.status === 401)
      return 'Chưa xác thực. Ở môi trường dev, bật AURA_DEV_PRINCIPAL_ENABLED=true trong backend/.env rồi khởi động lại backend.'
    if (err.status === 503) return 'Cơ sở dữ liệu chưa sẵn sàng. Kiểm tra AURA_DATABASE_URL và chạy migration.'
    if (err.status === 404) return 'Không tìm thấy nhắc nhở (có thể đã bị xóa).'
    if (err.status === 409) return 'Nhắc nhở đã hủy không thể hoàn thành. Hãy mở lại trước.'
    return err.message
  }
  return err instanceof Error ? err.message : 'Lỗi không xác định'
}

const typeLabel = (t: ReminderType) => REMINDER_TYPES.find((x) => x.value === t)?.label ?? t
const statusLabel = (s: ReminderStatus) => REMINDER_STATUSES.find((x) => x.value === s)?.label ?? s

interface Props {
  /** Open this reminder in the edit form on arrival (e.g. from the dashboard card). */
  openReminderId?: string | null
}

export function RemindersPage({ openReminderId = null }: Props = {}) {
  const [reminders, setReminders] = useState<Reminder[] | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [loadedAt, setLoadedAt] = useState(0)
  const [vehicles, setVehicles] = useState<VehicleProfile[] | null>(null)
  const [filters, setFilters] = useState<ReminderFilters>({})
  const [mode, setMode] = useState<Mode>({ kind: 'list' })
  const [busy, setBusy] = useState(false)
  const [actionError, setActionError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [confirmDelete, setConfirmDelete] = useState<string | null>(null)

  const load = useCallback(async () => {
    try {
      const list = await api.listReminders(filters)
      setReminders(list.items)
      setLoadedAt(Date.now())
      setLoadError(null)
    } catch (err) {
      setReminders(null) // never show a stale list as current
      setLoadError(explainError(err))
    }
  }, [filters])

  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect -- state is set after the awaited request
    void load()
  }, [load])

  useEffect(() => {
    if (!openReminderId) return
    // Fetched by id (not taken from the list) so it opens whatever the filters/page are.
    let cancelled = false
    api.getReminder(openReminderId).then(
      (reminder) => {
        if (!cancelled) setMode({ kind: 'edit', reminder })
      },
      (err: unknown) => {
        if (!cancelled) setActionError(explainError(err))
      },
    )
    return () => {
      cancelled = true
    }
  }, [openReminderId])

  useEffect(() => {
    // Vehicle names for the form and list; reminders still work if this fails.
    api.listVehicles().then(
      (list) => setVehicles(list.items),
      () => setVehicles(null),
    )
  }, [])

  async function run(action: () => Promise<unknown>, success: string) {
    setBusy(true)
    setActionError(null)
    setNotice(null)
    try {
      await action()
      // Report success only after the backend confirmed it.
      setNotice(success)
      setMode({ kind: 'list' })
      setConfirmDelete(null)
      await load()
    } catch (err) {
      setActionError(explainError(err))
    } finally {
      setBusy(false)
    }
  }

  const save = (payload: ReminderCreate | ReminderUpdate) =>
    mode.kind === 'edit'
      ? run(() => api.updateReminder(mode.reminder.id, payload), 'Đã lưu thay đổi nhắc nhở.')
      : run(() => api.createReminder(payload as ReminderCreate), 'Đã tạo nhắc nhở.')

  const setFilter = <K extends keyof ReminderFilters>(key: K, value: string) =>
    setFilters((f) => ({ ...f, [key]: value === '' ? undefined : (value as ReminderFilters[K]) }))

  const vehicleName = (id: string | null) => (id ? vehicles?.find((v) => v.id === id)?.display_name ?? null : null)
  const isUpcoming = (r: Reminder) =>
    r.status === 'PENDING' && !r.is_overdue && new Date(r.remind_at).getTime() - loadedAt <= UPCOMING_MS
  const filtered = Object.values(filters).some(Boolean)
  const idle = busy || mode.kind !== 'list'

  return (
    <div className="vehicles">
      <div className="page-head">
        <h1>Nhắc nhở</h1>
        {mode.kind === 'list' && (
          <button
            type="button"
            className="btn-primary"
            disabled={!!loadError}
            onClick={() => {
              setNotice(null)
              setActionError(null)
              setMode({ kind: 'create' })
            }}
          >
            Thêm nhắc nhở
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

      {(mode.kind === 'create' || mode.kind === 'edit') && (
        <ReminderForm
          key={mode.kind === 'edit' ? mode.reminder.id : 'new'}
          reminder={mode.kind === 'edit' ? mode.reminder : undefined}
          vehicles={vehicles}
          busy={busy}
          onSubmit={save}
          onCancel={() => {
            setActionError(null)
            setMode({ kind: 'list' })
          }}
        />
      )}

      <div className="card filters" role="group" aria-label="Bộ lọc nhắc nhở">
        <label>
          Trạng thái
          <select value={filters.status ?? ''} onChange={(e) => setFilter('status', e.target.value)}>
            <option value="">Tất cả</option>
            {REMINDER_STATUSES.map((s) => (
              <option key={s.value} value={s.value}>
                {s.label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Loại
          <select value={filters.reminder_type ?? ''} onChange={(e) => setFilter('reminder_type', e.target.value)}>
            <option value="">Tất cả</option>
            {REMINDER_TYPES.map((t) => (
              <option key={t.value} value={t.value}>
                {t.label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Thời hạn
          <select value={filters.due ?? ''} onChange={(e) => setFilter('due', e.target.value as DueFilter | '')}>
            <option value="">Tất cả</option>
            <option value="overdue">Quá hạn</option>
            <option value="upcoming">Sắp đến hạn (24 giờ)</option>
          </select>
        </label>
      </div>

      {loadError && (
        <div className="alert" role="alert">
          <strong>Không tải được danh sách nhắc nhở.</strong> {loadError}{' '}
          <button type="button" className="btn-ghost" onClick={() => void load()}>
            Thử lại
          </button>
        </div>
      )}
      {!loadError && reminders === null && <p className="muted">Đang tải nhắc nhở…</p>}
      {reminders?.length === 0 && (
        <p className="muted">
          {filtered ? 'Không có nhắc nhở nào khớp bộ lọc.' : 'Chưa có nhắc nhở nào. Chọn “Thêm nhắc nhở” để tạo.'}
        </p>
      )}

      {reminders && reminders.length > 0 && (
        <ul className="vehicle-list" aria-label="Danh sách nhắc nhở">
          {reminders.map((r) => (
            <li key={r.id} className={`card vehicle-item reminder-item${r.is_overdue ? ' is-overdue' : ''}`}>
              <div className="vehicle-main">
                <strong className="vehicle-name">{r.title}</strong>
                <span className="muted">
                  <time dateTime={r.remind_at}>{formatDateTime(r.remind_at)}</time> · {typeLabel(r.reminder_type)}
                  {vehicleName(r.vehicle_id) && ` · ${vehicleName(r.vehicle_id)}`}
                </span>
                {r.description && <span className="muted">{r.description}</span>}
              </div>
              <div className="vehicle-meta">
                {r.is_overdue && <span className="badge badge-overdue">Quá hạn</span>}
                {isUpcoming(r) && <span className="badge badge-upcoming">Sắp đến hạn</span>}
                <span className={`status reminder-${r.status.toLowerCase()}`}>{statusLabel(r.status)}</span>
              </div>
              {confirmDelete === r.id ? (
                <div className="confirm" role="group" aria-label={`Xác nhận xóa ${r.title}`}>
                  <span>Xóa nhắc nhở “{r.title}”? Không thể hoàn tác.</span>
                  <button
                    type="button"
                    className="btn-danger"
                    disabled={busy}
                    onClick={() => run(() => api.deleteReminder(r.id), `Đã xóa nhắc nhở “${r.title}”.`)}
                  >
                    Xác nhận xóa
                  </button>
                  <button type="button" className="btn-ghost" disabled={busy} onClick={() => setConfirmDelete(null)}>
                    Giữ lại
                  </button>
                </div>
              ) : (
                <div className="btn-row">
                  {r.status === 'PENDING' && (
                    <button
                      type="button"
                      className="btn-primary"
                      disabled={idle}
                      onClick={() => run(() => api.completeReminder(r.id), `Đã hoàn thành “${r.title}”.`)}
                    >
                      Hoàn thành
                    </button>
                  )}
                  {r.status === 'PENDING' ? (
                    <button
                      type="button"
                      disabled={idle}
                      onClick={() => run(() => api.updateReminder(r.id, { status: 'CANCELLED' }), `Đã hủy “${r.title}”.`)}
                    >
                      Hủy nhắc
                    </button>
                  ) : (
                    <button
                      type="button"
                      disabled={idle}
                      onClick={() => run(() => api.updateReminder(r.id, { status: 'PENDING' }), `Đã mở lại “${r.title}”.`)}
                    >
                      Mở lại
                    </button>
                  )}
                  <button
                    type="button"
                    disabled={idle}
                    onClick={() => {
                      setNotice(null)
                      setMode({ kind: 'edit', reminder: r })
                    }}
                  >
                    Sửa
                  </button>
                  <button
                    type="button"
                    disabled={idle}
                    onClick={() => {
                      setNotice(null)
                      setConfirmDelete(r.id)
                    }}
                  >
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
