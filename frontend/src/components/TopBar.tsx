import { useEffect, useState } from 'react'
import type { HealthResponse } from '../types/vehicle'

function useClock(): string {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 1000 * 15)
    return () => clearInterval(id)
  }, [])
  return now.toLocaleTimeString('vi-VN', {
    timeZone: 'Asia/Ho_Chi_Minh',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })
}

const DB_TEXT = { ok: 'CSDL OK', unavailable: 'CSDL lỗi', not_configured: 'CSDL chưa cấu hình' } as const

interface Props {
  vehicleName: string | null
  health: HealthResponse | null
  healthError: string | null
}

export function TopBar({ vehicleName, health, healthError }: Props) {
  const clock = useClock()
  const online = !!health && !healthError
  return (
    <header className="topbar">
      <div className="topbar-vehicle">
        <span className="muted">Xe đang hoạt động</span>
        <strong>{vehicleName ?? '—'}</strong>
      </div>
      <time className="topbar-clock" aria-label="Giờ hiện tại (Asia/Ho_Chi_Minh)">
        {clock}
      </time>
      <div className="topbar-status" data-testid="backend-status">
        <span className={`pill ${online ? 'pill-ok' : 'pill-err'}`}>
          {online ? 'Máy chủ trực tuyến' : 'Máy chủ ngoại tuyến'}
        </span>
        {online && (
          <span className={`pill ${health.checks.database === 'ok' ? 'pill-ok' : 'pill-warn'}`}>
            {DB_TEXT[health.checks.database]}
          </span>
        )}
      </div>
    </header>
  )
}
