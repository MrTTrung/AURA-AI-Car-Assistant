import { useState } from 'react'
import { api } from '../services/api'
import type { VehicleStatus } from '../types/vehicle'

interface Props {
  vehicleId: string
  status: VehicleStatus | null
  /** Called with the status returned by the backend, or with nothing to request a reload. */
  onChanged: (status?: VehicleStatus) => void
}

/** Developer panel for the SIMULATOR adapter of the active vehicle. Never controls a real vehicle. */
export function SimulatorControls({ vehicleId, status, onChanged }: Props) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function run(action: () => Promise<VehicleStatus | unknown>, returnsStatus: boolean) {
    setBusy(true)
    setError(null)
    try {
      const result = await action()
      onChanged(returnsStatus ? (result as VehicleStatus) : undefined)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Thao tác thất bại')
    } finally {
      setBusy(false)
    }
  }

  const connected = status?.connection === 'CONNECTED'
  const driving = status?.simulator_mode === 'DRIVING'
  const isSimulator = status?.data_source === 'SIMULATOR'

  if (status && !isSimulator) return null

  return (
    <section className="card sim-controls" aria-labelledby="sim-title">
      <h2 id="sim-title" className="card-title">
        Điều khiển Simulator <span className="badge badge-sim">SIMULATOR</span>
      </h2>
      <div className="btn-row">
        <button
          type="button"
          disabled={busy || !status || !connected}
          onClick={() => run(() => api.setVehicleSimulatorMode(vehicleId, driving ? 'PARKED' : 'DRIVING'), true)}
        >
          {driving ? 'Dừng xe' : 'Bắt đầu chạy'}
        </button>
        <button
          type="button"
          disabled={busy || !status}
          onClick={() =>
            run(() => (connected ? api.disconnectVehicle(vehicleId) : api.connectVehicle(vehicleId)), false)
          }
        >
          {connected ? 'Ngắt kết nối' : 'Kết nối'}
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
