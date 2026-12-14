const NAV = [
  { key: 'dashboard', label: 'Bảng điều khiển', ready: true },
  { key: 'assistant', label: 'Trợ lý', ready: false },
  { key: 'navigation', label: 'Dẫn đường', ready: false },
  { key: 'vehicle', label: 'Xe', ready: false },
  { key: 'personal', label: 'Cá nhân', ready: false },
] as const

export function Sidebar() {
  return (
    <nav className="sidebar" aria-label="Điều hướng chính">
      <div className="logo" aria-label="AURA">
        <span className="logo-mark" aria-hidden="true" />
        AURA
      </div>
      <ul>
        {NAV.map((item) => (
          <li key={item.key}>
            <button
              type="button"
              className={item.key === 'dashboard' ? 'nav-item active' : 'nav-item'}
              disabled={!item.ready}
              aria-current={item.key === 'dashboard' ? 'page' : undefined}
              title={item.ready ? undefined : 'Sắp có'}
            >
              {item.label}
              {!item.ready && <small>Sắp có</small>}
            </button>
          </li>
        ))}
      </ul>
    </nav>
  )
}
