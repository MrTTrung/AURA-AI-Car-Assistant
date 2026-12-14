import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import App from './App'
import { HEALTH_OK, jsonResponse, makeStatus } from './test/fixtures'

type Handler = (url: string, init?: RequestInit) => Response | Promise<Response>

function mockFetch(handler: Handler) {
  const fn = vi.fn((input: RequestInfo | URL, init?: RequestInit) =>
    Promise.resolve(handler(String(input), init)),
  )
  vi.stubGlobal('fetch', fn)
  return fn
}

describe('AURA Cockpit dashboard', () => {
  it('shows simulated vehicle data with a clear SIMULATOR label', async () => {
    mockFetch((url) => (url.endsWith('/api/health') ? jsonResponse(HEALTH_OK) : jsonResponse(makeStatus())))
    render(<App />)

    expect(await screen.findByTestId('speed-value')).toHaveTextContent('42')
    expect(screen.getByRole('note')).toHaveTextContent(/SIMULATOR/)
    expect(screen.getByRole('note')).toHaveTextContent(/không phải dữ liệu xe thật/)
    expect(screen.getByTestId('connection-state')).toHaveTextContent('Đã kết nối')
    expect(screen.getByTestId('fuel')).toHaveTextContent('61,5')
    await waitFor(() => expect(screen.getByTestId('backend-status')).toHaveTextContent('Máy chủ trực tuyến'))
    expect(screen.getByTestId('backend-status')).toHaveTextContent('CSDL chưa cấu hình')
  })

  it('never fabricates unsupported values (EV battery on a gasoline car)', async () => {
    mockFetch((url) => (url.endsWith('/api/health') ? jsonResponse(HEALTH_OK) : jsonResponse(makeStatus())))
    render(<App />)
    const ev = await screen.findByTestId('ev-battery')
    expect(ev).toHaveTextContent('—')
    expect(ev).toHaveTextContent('Xe không hỗ trợ')
  })

  it('shows no values when the adapter is disconnected', async () => {
    mockFetch((url) =>
      url.endsWith('/api/health') ? jsonResponse(HEALTH_OK) : jsonResponse(makeStatus('DISCONNECTED')),
    )
    render(<App />)
    expect(await screen.findByTestId('speed-value')).toHaveTextContent('—')
    expect(screen.getByTestId('connection-state')).toHaveTextContent('Mất kết nối')
    expect(within(screen.getByTestId('fuel')).getByText('Mất kết nối')).toBeInTheDocument()
  })

  it('reports backend offline instead of showing stale data', async () => {
    mockFetch(() => {
      throw new TypeError('Failed to fetch')
    })
    render(<App />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Không kết nối được máy chủ AURA')
    expect(screen.queryByTestId('speed-value')).not.toBeInTheDocument()
    await waitFor(() => expect(screen.getByTestId('backend-status')).toHaveTextContent('Máy chủ ngoại tuyến'))
  })

  it('simulator controls call the backend and render the returned state', async () => {
    const fetchMock = mockFetch((url, init) => {
      if (url.endsWith('/api/health')) return jsonResponse(HEALTH_OK)
      if (url.endsWith('/api/simulator/disconnect') && init?.method === 'POST')
        return jsonResponse(makeStatus('DISCONNECTED'))
      return jsonResponse(makeStatus())
    })
    render(<App />)
    await screen.findByTestId('speed-value')
    await userEvent.click(screen.getByRole('button', { name: 'Ngắt kết nối' }))

    expect(fetchMock).toHaveBeenCalledWith('/api/simulator/disconnect', expect.objectContaining({ method: 'POST' }))
    await waitFor(() => expect(screen.getByTestId('connection-state')).toHaveTextContent('Mất kết nối'))
  })

  it('navigates to the vehicle management screen', async () => {
    mockFetch((url) => {
      if (url.endsWith('/api/health')) return jsonResponse(HEALTH_OK)
      if (url.startsWith('/api/vehicles')) return jsonResponse({ items: [], total: 0, limit: 100, offset: 0 })
      return jsonResponse(makeStatus())
    })
    render(<App />)
    await userEvent.click(screen.getByRole('button', { name: 'Xe' }))
    expect(screen.getByRole('heading', { name: 'Quản lý xe' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Xe' })).toHaveAttribute('aria-current', 'page')
    expect(await screen.findByText(/Chưa có xe nào/)).toBeInTheDocument()
  })

  it('surfaces backend errors from simulator actions', async () => {
    mockFetch((url, init) => {
      if (url.endsWith('/api/health')) return jsonResponse(HEALTH_OK)
      if (url.endsWith('/api/simulator/mode') && init?.method === 'POST')
        return jsonResponse({ detail: 'Cannot start driving: simulated fuel tank is empty.' }, 409)
      const s = makeStatus()
      return jsonResponse({ ...s, simulator_mode: 'PARKED' })
    })
    render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: 'Bắt đầu chạy' }))
    expect(await screen.findByText(/fuel tank is empty/)).toBeInTheDocument()
  })
})
