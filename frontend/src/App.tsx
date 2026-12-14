import { useState } from 'react'
import { AssistantPage } from './components/assistant/AssistantPage'
import { Dashboard } from './components/Dashboard'
import { Sidebar, type View } from './components/Sidebar'
import { TopBar } from './components/TopBar'
import { UpcomingReminders } from './components/UpcomingReminders'
import { RemindersPage } from './components/reminders/RemindersPage'
import { VehiclesPage } from './components/vehicles/VehiclesPage'
import { usePolling } from './hooks/usePolling'
import { api } from './services/api'

const ACTIVE_POLL_MS = 5000
const HEALTH_POLL_MS = 10_000

export default function App() {
  const [view, setView] = useState<View>('dashboard')
  // Reminder to open in the Reminders screen (from the dashboard card); cleared on navigation.
  const [openReminderId, setOpenReminderId] = useState<string | null>(null)
  const navigate = (next: View) => {
    setOpenReminderId(null)
    setView(next)
  }
  // Backend is the source of truth for which vehicle is active.
  const active = usePolling(api.activeVehicle, ACTIVE_POLL_MS)
  const health = usePolling(api.health, HEALTH_POLL_MS)

  return (
    <div className="cockpit">
      <Sidebar current={view} onNavigate={navigate} />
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
            onOpenVehicles={() => navigate('vehicle')}
            reminders={
              <UpcomingReminders
                onViewAll={() => navigate('personal')}
                onOpen={(id) => {
                  setOpenReminderId(id)
                  setView('personal')
                }}
              />
            }
          />
        ) : view === 'assistant' ? (
          <AssistantPage />
        ) : view === 'vehicle' ? (
          <VehiclesPage onActiveChange={() => void active.refresh()} />
        ) : (
          <RemindersPage openReminderId={openReminderId} />
        )}
      </main>
    </div>
  )
}
