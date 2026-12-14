import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import App from './App'
import { HEALTH_OK, jsonResponse, makeProfile, makeStatus } from './test/fixtures'
import type { VehicleProfile } from './types/profile'
import type { Reminder } from './types/reminder'
import type { VehicleStatus } from './types/vehicle'

type Handler = (url: string, init?: RequestInit) => Response | Promise<Response> | undefined

const CAR = makeProfile()
const EMPTY_LIST = { items: [], total: 0, limit: 5, offset: 0 }

/** Default backend: health OK, CAR active, connected simulator status, no history. */
function mockFetch(handler: Handler = () => undefined, active: VehicleProfile | null = CAR) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const custom = await handler(url, init)
    if (custom) return custom
    if (url.endsWith('/api/health')) return jsonResponse(HEALTH_OK)
    if (url.endsWith('/api/vehicles/active')) return jsonResponse({ vehicle: active })
    if (url.endsWith('/status')) return jsonResponse(makeStatus())
    if (url.includes('/actions')) return jsonResponse(EMPTY_LIST)
    if (url.startsWith('/api/reminders')) return jsonResponse({ items: [], total: 0, limit: 5, offset: 0 })
    if (url.startsWith('/api/vehicles')) return jsonResponse({ items: [], total: 0, limit: 100, offset: 0 })
    return jsonResponse({ detail: 'unexpected' }, 500)
  })
  vi.stubGlobal('fetch', fn)
  return fn
}

describe('AURA Cockpit dashboard (active vehicle)', () => {
  it('shows the active vehicle and its simulated data with a SIMULATOR label', async () => {
    const fetchMock = mockFetch()
    render(<App />)

    expect(await screen.findByTestId('active-vehicle-name')).toHaveTextContent('Xe gia đình')
    expect(screen.getByText('Toyota · Vios · 2022')).toBeInTheDocument()
    expect(await screen.findByTestId('speed-value')).toHaveTextContent('42')
    expect(screen.getByRole('note')).toHaveTextContent(/SIMULATOR/)
    expect(screen.getByRole('note')).toHaveTextContent(/không phải dữ liệu xe thật/)
    expect(screen.getByTestId('connection-state')).toHaveTextContent('Đã kết nối')
    expect(screen.getByTestId('fuel')).toHaveTextContent('61,5')
    expect(await screen.findByText('Chưa có hành động nào.')).toBeInTheDocument()
    // Data comes from the active vehicle's endpoints, never the demo simulator.
    const urls = fetchMock.mock.calls.map(([u]) => String(u))
    expect(urls).toContain(`/api/vehicles/${CAR.id}/status`)
    expect(urls).toContain(`/api/vehicles/${CAR.id}/actions?limit=5`)
    expect(urls.some((u) => u.startsWith('/api/simulator'))).toBe(false)
    expect(within(screen.getByRole('banner')).getByText('Xe gia đình')).toBeInTheDocument()
    await waitFor(() => expect(screen.getByTestId('backend-status')).toHaveTextContent('Máy chủ trực tuyến'))
  })

  it('shows recent action history of the active vehicle', async () => {
    mockFetch((url) =>
      url.includes('/actions')
        ? jsonResponse({
            items: [
              {
                id: 'h1',
                vehicle_id: CAR.id,
                action: 'CLIMATE_ON',
                parameters: {},
                adapter_type: 'SIMULATOR',
                status: 'SUCCESS',
                result: { state: { climate_power: true, climate_target_c: 24, media_volume: 10, media_muted: false } },
                correlation_id: 'c1',
                created_at: '2026-12-14T08:00:00Z',
                completed_at: '2026-12-14T08:00:00Z',
              },
            ],
            total: 1,
            limit: 5,
            offset: 0,
          })
        : undefined,
    )
    render(<App />)
    const list = await screen.findByRole('list', { name: 'Hành động gần nhất' })
    expect(list).toHaveTextContent('Bật điều hòa')
    expect(list).toHaveTextContent('Thành công')
  })

  it('shows an empty state (and no vehicle data) when no vehicle is active', async () => {
    const fetchMock = mockFetch(() => undefined, null)
    render(<App />)
    expect(await screen.findByRole('heading', { name: 'Chưa chọn xe đang hoạt động' })).toBeInTheDocument()
    expect(screen.queryByTestId('speed-value')).not.toBeInTheDocument()
    expect(screen.queryByRole('note')).not.toBeInTheDocument()
    expect(fetchMock.mock.calls.some(([u]) => String(u).includes('/status'))).toBe(false)

    await userEvent.click(screen.getByRole('button', { name: 'Đi tới màn hình Xe' }))
    expect(screen.getByRole('heading', { name: 'Quản lý xe' })).toBeInTheDocument()
  })

  it('shows a loading state while the active vehicle is being fetched', async () => {
    let release: (r: Response) => void = () => {}
    mockFetch((url) =>
      url.endsWith('/api/vehicles/active') ? new Promise<Response>((r) => (release = r)) : undefined,
    )
    render(<App />)
    expect(screen.getByText('Đang tải xe đang hoạt động…')).toBeInTheDocument()
    release(jsonResponse({ vehicle: CAR }))
    expect(await screen.findByTestId('active-vehicle-name')).toBeInTheDocument()
  })

  it('reports backend offline instead of showing stale or demo data', async () => {
    mockFetch(() => {
      throw new TypeError('Failed to fetch')
    })
    render(<App />)
    const vehicleAlert = (await screen.findByText(/Không xác định được xe đang hoạt động/)).closest('[role="alert"]')
    expect(vehicleAlert).toHaveTextContent('Không kết nối được máy chủ AURA')
    expect(await screen.findByText(/Không tải được nhắc nhở/)).toBeInTheDocument()
    expect(screen.queryByTestId('speed-value')).not.toBeInTheDocument()
    expect(screen.queryByTestId('active-vehicle-name')).not.toBeInTheDocument()
    expect(screen.queryByRole('list', { name: 'Nhắc nhở đang chờ' })).not.toBeInTheDocument()
    await waitFor(() => expect(screen.getByTestId('backend-status')).toHaveTextContent('Máy chủ ngoại tuyến'))
  })

  it('clears the vehicle status when the status API fails', async () => {
    mockFetch((url) => (url.endsWith('/status') ? jsonResponse({ detail: 'Database unavailable' }, 503) : undefined))
    render(<App />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Không lấy được trạng thái xe')
    expect(screen.queryByTestId('speed-value')).not.toBeInTheDocument()
    expect(screen.queryByRole('note')).not.toBeInTheDocument()
  })

  it('never fabricates unsupported values (EV battery on a gasoline car)', async () => {
    mockFetch()
    render(<App />)
    const ev = await screen.findByTestId('ev-battery')
    expect(ev).toHaveTextContent('—')
    expect(ev).toHaveTextContent('Xe không hỗ trợ')
  })

  it('shows no values when the adapter is disconnected', async () => {
    mockFetch((url) => (url.endsWith('/status') ? jsonResponse(makeStatus('DISCONNECTED')) : undefined))
    render(<App />)
    expect(await screen.findByTestId('speed-value')).toHaveTextContent('—')
    expect(screen.getByTestId('connection-state')).toHaveTextContent('Mất kết nối')
    expect(within(screen.getByTestId('fuel')).getByText('Mất kết nối')).toBeInTheDocument()
  })

  it('simulator controls act on the active vehicle and render the returned state', async () => {
    const parked: VehicleStatus = { ...makeStatus(), simulator_mode: 'PARKED' }
    const fetchMock = mockFetch((url, init) => {
      if (url.endsWith('/simulator/mode') && init?.method === 'POST') return jsonResponse(makeStatus())
      if (url.endsWith('/status')) return jsonResponse(parked)
      return undefined
    })
    render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: 'Bắt đầu chạy' }))
    expect(fetchMock).toHaveBeenCalledWith(
      `/api/vehicles/${CAR.id}/simulator/mode`,
      expect.objectContaining({ method: 'POST', body: JSON.stringify({ mode: 'DRIVING' }) }),
    )
  })

  it('surfaces backend errors from simulator controls', async () => {
    mockFetch((url, init) => {
      if (url.endsWith('/simulator/mode') && init?.method === 'POST')
        return jsonResponse({ detail: 'Cannot start driving: simulated fuel tank is empty.' }, 409)
      if (url.endsWith('/status')) return jsonResponse({ ...makeStatus(), simulator_mode: 'PARKED' })
      return undefined
    })
    render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: 'Bắt đầu chạy' }))
    expect(await screen.findByText(/fuel tank is empty/)).toBeInTheDocument()
  })

  it('navigates to the reminders screen', async () => {
    mockFetch((url) =>
      url.startsWith('/api/reminders?') ? jsonResponse({ items: [], total: 0, limit: 100, offset: 0 }) : undefined,
    )
    render(<App />)
    await userEvent.click(screen.getByRole('button', { name: 'Nhắc nhở' }))
    expect(screen.getByRole('heading', { name: 'Nhắc nhở' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Nhắc nhở' })).toHaveAttribute('aria-current', 'page')
    expect(await screen.findByText(/Chưa có nhắc nhở nào/)).toBeInTheDocument()
  })

  it('navigates to the assistant screen and back', async () => {
    render(<App />)
    const nav = screen.getByRole('navigation', { name: 'Điều hướng chính' })
    const assistant = within(nav).getByRole('button', { name: 'Trợ lý' })
    expect(assistant).toBeEnabled()
    await userEvent.click(assistant)
    expect(screen.getByRole('heading', { name: 'Trợ lý AURA' })).toBeInTheDocument()
    expect(assistant).toHaveAttribute('aria-current', 'page')
    expect(screen.getByTestId('brain-notice')).toBeInTheDocument()
    // Navigation is still a "coming soon" item.
    expect(within(nav).getByRole('button', { name: /Dẫn đường/ })).toBeDisabled()

    await userEvent.click(within(nav).getByRole('button', { name: 'Bảng điều khiển' }))
    expect(screen.queryByRole('heading', { name: 'Trợ lý AURA' })).not.toBeInTheDocument()
  })

  it('dashboard follows the newly selected active vehicle', async () => {
    const other = makeProfile({ id: '22222222-2222-4222-8222-222222222222', display_name: 'Xe điện', is_active: false })
    let vehicles: VehicleProfile[] = [{ ...CAR, is_active: false }, other]
    let active: VehicleProfile | null = null
    mockFetch((url, init) => {
      if (url.endsWith('/api/vehicles/active')) return jsonResponse({ vehicle: active })
      if (url.endsWith(`/${other.id}/activate`) && init?.method === 'POST') {
        vehicles = vehicles.map((v) => ({ ...v, is_active: v.id === other.id }))
        active = vehicles.find((v) => v.id === other.id)!
        return jsonResponse(active)
      }
      if (url.startsWith('/api/vehicles?')) return jsonResponse({ items: vehicles, total: 2, limit: 100, offset: 0 })
      return undefined
    })
    const user = userEvent.setup()
    render(<App />)
    expect(await screen.findByRole('heading', { name: 'Chưa chọn xe đang hoạt động' })).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Đi tới màn hình Xe' }))
    const item = (await screen.findByText('Xe điện')).closest('li')!
    await user.click(within(item).getByRole('button', { name: 'Chọn làm xe hoạt động' }))
    expect(await screen.findByRole('status')).toHaveTextContent('Đã chọn “Xe điện” làm xe hoạt động.')
    await waitFor(() => expect(within(screen.getByRole('banner')).getByText('Xe điện')).toBeInTheDocument())

    await user.click(screen.getByRole('button', { name: 'Bảng điều khiển' }))
    expect(await screen.findByTestId('active-vehicle-name')).toHaveTextContent('Xe điện')
  })
})

describe('Dashboard → upcoming reminders', () => {
  const HOUR = 3600 * 1000
  const rem = (over: Partial<Reminder>): Reminder => ({
    id: 'r',
    vehicle_id: null,
    title: 'Nhắc',
    description: null,
    reminder_type: 'GENERAL',
    remind_at: new Date(Date.now() + 48 * HOUR).toISOString(),
    status: 'PENDING',
    completed_at: null,
    created_at: '2026-12-14T08:00:00Z',
    updated_at: '2026-12-14T08:00:00Z',
    is_overdue: false,
    ...over,
  })

  /** Stateful reminders backend so changes made on the Reminders screen are visible to the card. */
  function remindersBackend(initial: Reminder[], active: VehicleProfile | null = null) {
    let items = [...initial]
    return mockFetch((url, init) => {
      if (!url.startsWith('/api/reminders')) return undefined
      const method = init?.method ?? 'GET'
      const id = url.match(/\/api\/reminders\/([^/?]+)/)?.[1]
      if (method === 'GET' && id) return jsonResponse(items.find((r) => r.id === id))
      if (method === 'GET') {
        const status = new URL(url, 'http://x').searchParams.get('status')
        const list = items.filter((r) => !status || r.status === status)
        return jsonResponse({ items: list, total: list.length, limit: 100, offset: 0 })
      }
      if (method === 'POST' && url.endsWith('/complete'))
        items = items.map((r) => (r.id === id ? { ...r, status: 'COMPLETED', completed_at: new Date().toISOString() } : r))
      if (method === 'PATCH') {
        const body = JSON.parse(String(init?.body))
        items = items.map((r) => (r.id === id ? { ...r, ...body } : r))
      }
      return jsonResponse(items.find((r) => r.id === id))
    }, active)
  }

  it('is shown even when no vehicle is active, and "Xem tất cả" opens Reminders', async () => {
    remindersBackend([rem({ id: 'a', title: 'Đổ xăng' })])
    render(<App />)
    expect(await screen.findByRole('heading', { name: 'Chưa chọn xe đang hoạt động' })).toBeInTheDocument()
    expect(await screen.findByRole('button', { name: 'Mở nhắc nhở Đổ xăng' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Xem tất cả' }))
    expect(screen.getByRole('heading', { name: 'Nhắc nhở' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Nhắc nhở' })).toHaveAttribute('aria-current', 'page')
  })

  it('opening a reminder shows it in the edit form', async () => {
    const fetchMock = remindersBackend([rem({ id: 'a', title: 'Đổ xăng' }), rem({ id: 'b', title: 'Đăng kiểm' })], CAR)
    const user = userEvent.setup()
    render(<App />)
    await user.click(await screen.findByRole('button', { name: 'Mở nhắc nhở Đăng kiểm' }))
    expect(await screen.findByRole('heading', { name: 'Sửa nhắc nhở' })).toBeInTheDocument()
    expect(screen.getByLabelText('Tiêu đề *')).toHaveValue('Đăng kiểm')
    expect(fetchMock.mock.calls.map(([u]) => String(u))).toContain('/api/reminders/b')
    // Navigating away and back to Reminders does not reopen it.
    await user.click(screen.getByRole('button', { name: 'Bảng điều khiển' }))
    await user.click(screen.getByRole('button', { name: 'Nhắc nhở' }))
    expect(await screen.findByText('Đổ xăng')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Sửa nhắc nhở' })).not.toBeInTheDocument()
  })

  it('reflects reminders completed or cancelled on the Reminders screen', async () => {
    remindersBackend([
      rem({ id: 'a', title: 'A', remind_at: new Date(Date.now() + 1 * HOUR).toISOString() }),
      rem({ id: 'b', title: 'B', remind_at: new Date(Date.now() + 2 * HOUR).toISOString() }),
      rem({ id: 'c', title: 'C', remind_at: new Date(Date.now() + 3 * HOUR).toISOString() }),
    ])
    const user = userEvent.setup()
    render(<App />)
    const card = await screen.findByRole('list', { name: 'Nhắc nhở đang chờ' })
    expect(within(card).getAllByRole('button')).toHaveLength(3)

    await user.click(screen.getByRole('button', { name: 'Xem tất cả' }))
    await user.click(within((await screen.findByText('A')).closest('li')!).getByRole('button', { name: 'Hoàn thành' }))
    await screen.findByText('Đã hoàn thành “A”.')
    await user.click(within(screen.getByText('B').closest('li')!).getByRole('button', { name: 'Hủy nhắc' }))
    await screen.findByText('Đã hủy “B”.')

    await user.click(screen.getByRole('button', { name: 'Bảng điều khiển' }))
    await waitFor(() =>
      expect(
        within(screen.getByRole('list', { name: 'Nhắc nhở đang chờ' }))
          .getAllByRole('button')
          .map((b) => b.getAttribute('aria-label')),
      ).toEqual(['Mở nhắc nhở C']),
    )
  })
})
