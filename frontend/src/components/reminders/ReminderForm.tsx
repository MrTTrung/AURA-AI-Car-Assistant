import { useId, useState, type FormEvent } from 'react'
import type { VehicleProfile } from '../../types/profile'
import { REMINDER_TYPES, type Reminder, type ReminderCreate, type ReminderType, type ReminderUpdate } from '../../types/reminder'
import { isoToVnLocal, vnLocalToIso } from '../../utils/datetime'

interface FormState {
  title: string
  description: string
  reminder_type: ReminderType
  remind_at: string // datetime-local value, Vietnam time
  vehicle_id: string // '' = no vehicle
}

function toState(r?: Reminder): FormState {
  return {
    title: r?.title ?? '',
    description: r?.description ?? '',
    reminder_type: r?.reminder_type ?? 'GENERAL',
    remind_at: r ? isoToVnLocal(r.remind_at) : '',
    vehicle_id: r?.vehicle_id ?? '',
  }
}

interface Props {
  reminder?: Reminder
  vehicles: VehicleProfile[] | null
  busy: boolean
  onSubmit: (payload: ReminderCreate | ReminderUpdate) => void
  onCancel: () => void
}

export function ReminderForm({ reminder, vehicles, busy, onSubmit, onCancel }: Props) {
  const [form, setForm] = useState<FormState>(() => toState(reminder))
  const [initial] = useState<FormState>(() => toState(reminder))
  const [localError, setLocalError] = useState<string | null>(null)
  const id = useId()
  const set = (key: keyof FormState) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [key]: e.target.value }))

  function submit(e: FormEvent) {
    e.preventDefault()
    const title = form.title.trim()
    if (title === '') return setLocalError('Vui lòng nhập tiêu đề nhắc nhở.')
    const remindAt = vnLocalToIso(form.remind_at)
    if (!remindAt) return setLocalError('Vui lòng chọn ngày và giờ nhắc.')
    setLocalError(null)
    const full: ReminderCreate = {
      title,
      description: form.description.trim() || null,
      reminder_type: form.reminder_type,
      remind_at: remindAt,
      vehicle_id: form.vehicle_id || null,
    }
    if (!reminder) return onSubmit(full)
    // Edit: send only what changed, so editing the title of an overdue reminder
    // does not re-validate its (past) time.
    const patch: ReminderUpdate = {}
    if (title !== initial.title.trim()) patch.title = full.title
    if (form.description.trim() !== initial.description.trim()) patch.description = full.description
    if (form.reminder_type !== initial.reminder_type) patch.reminder_type = full.reminder_type
    if (form.remind_at !== initial.remind_at) patch.remind_at = full.remind_at
    if (form.vehicle_id !== initial.vehicle_id) patch.vehicle_id = full.vehicle_id
    if (Object.keys(patch).length === 0) return setLocalError('Chưa có thay đổi nào để lưu.')
    onSubmit(patch)
  }

  return (
    <form className="card vehicle-form" onSubmit={submit} aria-labelledby={`${id}-title`} noValidate>
      <h2 id={`${id}-title`} className="card-title">
        {reminder ? 'Sửa nhắc nhở' : 'Thêm nhắc nhở'}
      </h2>
      <div className="form-grid">
        <label>
          Tiêu đề *
          <input value={form.title} onChange={set('title')} maxLength={200} required />
        </label>
        <label>
          Thời gian nhắc * (giờ Việt Nam)
          <input type="datetime-local" value={form.remind_at} onChange={set('remind_at')} required />
        </label>
        <label>
          Loại nhắc nhở
          <select value={form.reminder_type} onChange={set('reminder_type')}>
            {REMINDER_TYPES.map((t) => (
              <option key={t.value} value={t.value}>
                {t.label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Xe liên quan
          <select value={form.vehicle_id} onChange={set('vehicle_id')} disabled={vehicles === null}>
            <option value="">Không gắn xe</option>
            {vehicles?.map((v) => (
              <option key={v.id} value={v.id}>
                {v.display_name}
              </option>
            ))}
          </select>
        </label>
        <label className="form-wide">
          Ghi chú
          <textarea value={form.description} onChange={set('description')} maxLength={2000} rows={3} />
        </label>
      </div>
      <p className="muted">Nhắc nhở chỉ hiển thị trong ứng dụng (chưa gửi SMS, email hay thông báo đẩy).</p>
      {localError && (
        <p className="error-text" role="alert">
          {localError}
        </p>
      )}
      <div className="btn-row">
        <button type="submit" className="btn-primary" disabled={busy}>
          {busy ? 'Đang lưu…' : 'Lưu'}
        </button>
        <button type="button" className="btn-ghost" onClick={onCancel} disabled={busy}>
          Hủy
        </button>
      </div>
    </form>
  )
}
