export type View = 'dashboard' | 'assistant' | 'vehicle' | 'personal'

const NAV: { key: string; label: string; view: View | null }[] = [
  { key: 'dashboard', label: 'Bảng điều khiển', view: 'dashboard' },
  { key: 'assistant', label: 'Trợ lý', view: 'assistant' },
  { key: 'navigation', label: 'Dẫn đường', view: null },
  { key: 'vehicle', label: 'Xe', view: 'vehicle' },
  { key: 'personal', label: 'Nhắc nhở', view: 'personal' },
]

interface Props {
  current: View
  onNavigate: (view: View) => void
}

export function Sidebar({ current, onNavigate }: Props) {
  return (
    <nav className="sidebar" aria-label="Điều hướng chính">
      <div className="logo" aria-label="AURA">
        <span className="logo-mark" aria-hidden="true" />
        AURA
      </div>
      <ul>
        {NAV.map((item) => {
          const active = item.view === current
          return (
            <li key={item.key}>
              <button
                type="button"
                className={active ? 'nav-item active' : 'nav-item'}
                disabled={item.view === null}
                aria-current={active ? 'page' : undefined}
                title={item.view === null ? 'Sắp có' : undefined}
                onClick={() => item.view && onNavigate(item.view)}
              >
                {item.label}
                {item.view === null && <small>Sắp có</small>}
              </button>
            </li>
          )
        })}
      </ul>
    </nav>
  )
}
