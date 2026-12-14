import { useState } from 'react'
import { Dashboard } from './components/Dashboard'
import { Sidebar, type View } from './components/Sidebar'
import { TopBar } from './components/TopBar'
import { RemindersPage } from './components/reminders/RemindersPage'
import { VehiclesPage } from './components/vehicles/VehiclesPage'
import { usePolling } from './hooks/usePolling'
import { api } from './services/api'

const ACTIVE_POLL_MS = 5000
const HEALTH_POLL_MS = 10_000

export default function App() {
  const [view, setView] = useState<View>('dashboard')
  // Backend is the source of truth for which vehicle is active.
  const active = usePolling(api.activeVehicle, ACTIVE_POLL_MS)
  const health = usePolling(api.health, HEALTH_POLL_MS)

  return (
    <div className="cockpit">
      <Sidebar current={view} onNavigate={setView} />
      <main className="main">
        <TopBar
          vehicleName={active.data?.vehicle?.display_name ?? null}
          health={health.data}
          healthError={health.error}
        />
        {view === 'dashboard' ? (
          <Dashboard
            active={active.data}
            activeError={active.error}
            activeLoading={active.loading}
            onOpenVehicles={() => setView('vehicle')}
          />
        ) : view === 'vehicle' ? (
          <VehiclesPage onActiveChange={() => void active.refresh()} />
        ) : (
          <RemindersPage />
        )}
      </main>
    </div>
  )
}
