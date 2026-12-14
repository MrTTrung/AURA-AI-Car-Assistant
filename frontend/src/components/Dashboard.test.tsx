import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { jsonResponse, makeProfile, makeStatus } from '../test/fixtures'
import { Dashboard } from './Dashboard'

describe('Dashboard', () => {
  it('never shows the previous vehicle data after the active vehicle changes', async () => {
    const a = makeProfile({ id: 'a', display_name: 'Xe A' })
    const b = makeProfile({ id: 'b', display_name: 'Xe B' })
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL) => {
        const url = String(input)
        if (url.startsWith('/api/vehicles/b/')) return new Promise<Response>(() => {}) // B never answers
        if (url.endsWith('/status')) return Promise.resolve(jsonResponse(makeStatus()))
        return Promise.resolve(jsonResponse({ items: [], total: 0, limit: 5, offset: 0 }))
      }),
    )
    const props = { activeError: null, activeLoading: false, onOpenVehicles: () => {} }
    const { rerender } = render(<Dashboard active={{ vehicle: a }} {...props} />)
    expect(await screen.findByTestId('speed-value')).toHaveTextContent('42')

    rerender(<Dashboard active={{ vehicle: b }} {...props} />)
    expect(screen.getByTestId('active-vehicle-name')).toHaveTextContent('Xe B')
    expect(screen.queryByTestId('speed-value')).not.toBeInTheDocument()
    expect(screen.getByText('Đang tải trạng thái xe…')).toBeInTheDocument()
  })

  it('hides vehicle data while the active vehicle cannot be determined', () => {
    render(<Dashboard active={null} activeError="HTTP 500" activeLoading={false} onOpenVehicles={() => {}} />)
    expect(screen.getByRole('alert')).toHaveTextContent('Không xác định được xe đang hoạt động')
    expect(screen.queryByTestId('active-vehicle-name')).not.toBeInTheDocument()
  })
})
