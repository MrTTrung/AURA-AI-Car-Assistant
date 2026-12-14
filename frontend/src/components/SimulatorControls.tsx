import { useState } from 'react'
import { api } from '../services/api'
import type { VehicleStatus } from '../types/vehicle'

interface Props {
  status: VehicleStatus | null
  onUpdate: (status: VehicleStatus) => void
}

/** Developer panel for the SIMULATOR adapter only. Never controls a real vehicle. */
export function SimulatorControls({ status, onUpdate }: Props) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function run(action: () => Promise<VehicleStatus>) {
    setBusy(true)
    setError(null)
    try {
      onUpdate(await action())
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Thao tác thất bại')
    } finally {
      setBusy(false)
    }
  }

  const connected = status?.connection === 'CONNECTED'
  const driving = status?.simulator_mode === 'DRIVING'

  return (
    <section className="card sim-controls" aria-labelledby="sim-title">
      <h2 id="sim-title" className="card-title">
        Điều khiển Simulator <span className="badge badge-sim">SIMULATOR</span>
      </h2>
      <div className="btn-row">
        <button
          type="button"
          disabled={busy || !status}
          onClick={() => run(() => api.simulatorMode(driving ? 'PARKED' : 'DRIVING'))}
        >
          {driving ? 'Dừng xe' : 'Bắt đầu chạy'}
        </button>
        <button
          type="button"
          disabled={busy || !status}
          onClick={() => run(connected ? api.simulatorDisconnect : api.simulatorConnect)}
        >
          {connected ? 'Ngắt kết nối' : 'Kết nối lại'}
        </button>
        <button type="button" disabled={busy || !status} onClick={() => run(api.simulatorFault)}>
          Giả lập lỗi
        </button>
        <button type="button" className="btn-ghost" disabled={busy} onClick={() => run(api.simulatorReset)}>
          Đặt lại
        </button>
      </div>
      {error && (
        <p className="error-text" role="alert">
          {error}
        </p>
      )}
    </section>
  )
}
