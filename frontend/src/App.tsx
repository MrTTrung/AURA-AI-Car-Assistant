import { Dashboard } from './components/Dashboard'
import { Sidebar } from './components/Sidebar'
import { TopBar } from './components/TopBar'
import { usePolling } from './hooks/usePolling'
import { api } from './services/api'

const STATUS_POLL_MS = 1000
const HEALTH_POLL_MS = 10_000

export default function App() {
  const vehicle = usePolling(api.simulatorStatus, STATUS_POLL_MS)
  const health = usePolling(api.health, HEALTH_POLL_MS)

  return (
    <div className="cockpit">
      <Sidebar />
      <main className="main">
        <TopBar
          vehicleName={vehicle.data?.vehicle.display_name ?? null}
          health={health.data}
          healthError={health.error}
        />
        <Dashboard
          status={vehicle.data}
          error={vehicle.error}
          loading={vehicle.loading}
          onStatus={vehicle.setData}
        />
      </main>
    </div>
  )
}
