import { useId, useState, type FormEvent } from 'react'
import { FUEL_TYPES, type FuelType, type VehicleCreate, type VehicleProfile } from '../../types/profile'

const NO_TANK: FuelType[] = ['EV']
const NO_BATTERY: FuelType[] = ['GASOLINE', 'DIESEL']

interface FormState {
  display_name: string
  make: string
  model: string
  year: string
  fuel_type: FuelType
  tank_capacity_l: string
  battery_capacity_kwh: string
}

function toState(v?: VehicleProfile): FormState {
  return {
    display_name: v?.display_name ?? '',
    make: v?.make ?? '',
    model: v?.model ?? '',
    year: v?.year?.toString() ?? '',
    fuel_type: v?.fuel_type ?? 'GASOLINE',
    tank_capacity_l: v?.tank_capacity_l?.toString() ?? '',
    battery_capacity_kwh: v?.battery_capacity_kwh?.toString() ?? '',
  }
}

const text = (s: string) => (s.trim() === '' ? null : s.trim())
const num = (s: string) => (s.trim() === '' ? null : Number(s))

function toPayload(f: FormState): VehicleCreate {
  return {
    display_name: f.display_name.trim(),
    make: text(f.make),
    model: text(f.model),
    year: num(f.year),
    fuel_type: f.fuel_type,
    tank_capacity_l: NO_TANK.includes(f.fuel_type) ? null : num(f.tank_capacity_l),
    battery_capacity_kwh: NO_BATTERY.includes(f.fuel_type) ? null : num(f.battery_capacity_kwh),
  }
}

interface Props {
  vehicle?: VehicleProfile
  busy: boolean
  onSubmit: (payload: VehicleCreate) => void
  onCancel: () => void
}

export function VehicleForm({ vehicle, busy, onSubmit, onCancel }: Props) {
  const [form, setForm] = useState<FormState>(() => toState(vehicle))
  const [localError, setLocalError] = useState<string | null>(null)
  const id = useId()
  const set = (key: keyof FormState) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [key]: e.target.value }))

  function submit(e: FormEvent) {
    e.preventDefault()
    if (form.display_name.trim() === '') {
      setLocalError('Vui lòng nhập tên xe.')
      return
    }
    setLocalError(null)
    onSubmit(toPayload(form))
  }

  const showTank = !NO_TANK.includes(form.fuel_type)
  const showBattery = !NO_BATTERY.includes(form.fuel_type)

  return (
    <form className="card vehicle-form" onSubmit={submit} aria-labelledby={`${id}-title`} noValidate>
      <h2 id={`${id}-title`} className="card-title">
        {vehicle ? 'Sửa hồ sơ xe' : 'Thêm xe mới'}
      </h2>
      <div className="form-grid">
        <label>
          Tên xe *
          <input value={form.display_name} onChange={set('display_name')} maxLength={100} required />
        </label>
        <label>
          Hãng
          <input value={form.make} onChange={set('make')} maxLength={60} />
        </label>
        <label>
          Dòng xe
          <input value={form.model} onChange={set('model')} maxLength={60} />
        </label>
        <label>
          Năm sản xuất
          <input type="number" inputMode="numeric" min={1900} max={2100} value={form.year} onChange={set('year')} />
        </label>
        <label>
          Nhiên liệu / động lực *
          <select value={form.fuel_type} onChange={set('fuel_type')}>
            {FUEL_TYPES.map((f) => (
              <option key={f.value} value={f.value}>
                {f.label}
              </option>
            ))}
          </select>
        </label>
        {showTank && (
          <label>
            Dung tích bình (lít)
            <input type="number" inputMode="decimal" min={0.01} step={0.01} value={form.tank_capacity_l} onChange={set('tank_capacity_l')} />
          </label>
        )}
        {showBattery && (
          <label>
            Dung lượng pin (kWh)
            <input type="number" inputMode="decimal" min={0.01} step={0.01} value={form.battery_capacity_kwh} onChange={set('battery_capacity_kwh')} />
          </label>
        )}
      </div>
      <p className="muted">
        Nguồn dữ liệu: <span className="badge badge-sim">SIMULATOR</span> — Phase A chỉ hỗ trợ xe mô phỏng.
      </p>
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
