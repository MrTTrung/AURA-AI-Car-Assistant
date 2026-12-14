import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { jsonResponse, makeStatus } from '../../test/fixtures'
import type { VehicleProfile } from '../../types/profile'
import { VehiclesPage } from './VehiclesPage'

function vehicle(over: Partial<VehicleProfile> = {}): VehicleProfile {
  return {
    id: '6a2affdf-42e7-4b5b-b0a2-2bd164bc1fd2',
    display_name: 'Xe gia đình',
    make: 'Toyota',
    model: 'Vios',
    year: 2022,
    fuel_type: 'GASOLINE',
    tank_capacity_l: 42,
    battery_capacity_kwh: null,
    adapter_type: 'SIMULATOR',
    connection_status: 'DISCONNECTED',
    is_active: false,
    created_at: '2026-12-14T08:00:00Z',
    updated_at: '2026-12-14T08:00:00Z',
    ...over,
  }
}

interface Call {
  method: string
  url: string
  body: unknown
}

/** Minimal in-memory backend for /api/vehicles. */
function fakeBackend(initial: VehicleProfile[] = []) {
  let items = [...initial]
  const calls: Call[] = []
  let nextError: Response | null = null
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = init?.method ?? 'GET'
    const body = init?.body ? JSON.parse(String(init.body)) : undefined
    calls.push({ method, url, body })
    if (nextError && method !== 'GET') {
      const r = nextError
      nextError = null
      return r
    }
    const idMatch = url.match(/\/api\/vehicles\/([^?]+)/)
    if (method === 'GET') return jsonResponse({ items, total: items.length, limit: 100, offset: 0 })
    const sel = url.match(/\/api\/vehicles\/([^/]+)\/(activate|deactivate)$/)
    if (method === 'POST' && sel) {
      const [, id, op] = sel
      // Same rule as the backend: at most one active vehicle per user.
      items = items.map((v) =>
        op === 'activate' ? { ...v, is_active: v.id === id } : v.id === id ? { ...v, is_active: false } : v,
      )
      return jsonResponse(items.find((v) => v.id === id))
    }
    if (method === 'POST') {
      const created = vehicle({ ...body, id: `id-${items.length + 1}` })
      items = [created, ...items]
      return jsonResponse(created, 201)
    }
    if (method === 'PATCH' && idMatch) {
      items = items.map((v) => (v.id === idMatch[1] ? { ...v, ...body } : v))
      return jsonResponse(items.find((v) => v.id === idMatch[1]))
    }
    if (method === 'DELETE' && idMatch) {
      items = items.filter((v) => v.id !== idMatch[1])
      return new Response(null, { status: 204 })
    }
    return jsonResponse({ detail: 'unexpected' }, 500)
  })
  vi.stubGlobal('fetch', fn)
  return {
    calls,
    failNext: (r: Response) => {
      nextError = r
    },
  }
}

describe('VehiclesPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('lists the vehicles returned by the backend', async () => {
    fakeBackend([vehicle(), vehicle({ id: 'ev-1', display_name: 'Xe điện', fuel_type: 'EV', tank_capacity_l: null, battery_capacity_kwh: 60 })])
    render(<VehiclesPage />)
    const list = await screen.findByRole('list', { name: 'Danh sách xe' })
    expect(within(list).getAllByRole('listitem')).toHaveLength(2)
    expect(list).toHaveTextContent('Toyota · Vios · 2022')
    expect(list).toHaveTextContent('Pin 60 kWh')
    expect(within(list).getAllByText('SIMULATOR')).toHaveLength(2)
  })

  it('shows an empty state', async () => {
    fakeBackend([])
    render(<VehiclesPage />)
    expect(await screen.findByText(/Chưa có xe nào/)).toBeInTheDocument()
  })

  it('creates a vehicle without sending any ownership field', async () => {
    const backend = fakeBackend([])
    const user = userEvent.setup()
    render(<VehiclesPage />)
    await user.click(await screen.findByRole('button', { name: 'Thêm xe' }))
    await user.type(screen.getByLabelText('Tên xe *'), '  Xe mới  ')
    await user.type(screen.getByLabelText('Hãng'), 'Mazda')
    await user.type(screen.getByLabelText('Năm sản xuất'), '2024')
    await user.type(screen.getByLabelText('Dung tích bình (lít)'), '50')
    await user.click(screen.getByRole('button', { name: 'Lưu' }))

    expect(await screen.findByRole('status')).toHaveTextContent('Đã thêm xe mới.')
    const post = backend.calls.find((c) => c.method === 'POST')!
    expect(post.url).toBe('/api/vehicles')
    expect(post.body).toEqual({
      display_name: 'Xe mới',
      make: 'Mazda',
      model: null,
      year: 2024,
      fuel_type: 'GASOLINE',
      tank_capacity_l: 50,
      battery_capacity_kwh: null,
    })
    expect(Object.keys(post.body as object)).not.toContain('owner_id')
    expect(await screen.findByText('Xe mới')).toBeInTheDocument()
  })

  it('hides the tank field for EVs and never sends a tank capacity', async () => {
    const backend = fakeBackend([])
    const user = userEvent.setup()
    render(<VehiclesPage />)
    await user.click(await screen.findByRole('button', { name: 'Thêm xe' }))
    await user.type(screen.getByLabelText('Tên xe *'), 'EV')
    await user.type(screen.getByLabelText('Dung tích bình (lít)'), '40')
    await user.selectOptions(screen.getByLabelText('Nhiên liệu / động lực *'), 'EV')
    expect(screen.queryByLabelText('Dung tích bình (lít)')).not.toBeInTheDocument()
    await user.type(screen.getByLabelText('Dung lượng pin (kWh)'), '75.5')
    await user.click(screen.getByRole('button', { name: 'Lưu' }))
    await screen.findByRole('status')
    const post = backend.calls.find((c) => c.method === 'POST')!
    expect(post.body).toMatchObject({ fuel_type: 'EV', tank_capacity_l: null, battery_capacity_kwh: 75.5 })
  })

  it('requires a name before calling the backend', async () => {
    const backend = fakeBackend([])
    const user = userEvent.setup()
    render(<VehiclesPage />)
    await user.click(await screen.findByRole('button', { name: 'Thêm xe' }))
    await user.click(screen.getByRole('button', { name: 'Lưu' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Vui lòng nhập tên xe.')
    expect(backend.calls.some((c) => c.method === 'POST')).toBe(false)
  })

  it('shows backend validation errors and does not claim success', async () => {
    const backend = fakeBackend([])
    backend.failNext(jsonResponse({ detail: [{ loc: ['body', 'year'], msg: 'Input should be less than or equal to 2100' }] }, 422))
    const user = userEvent.setup()
    render(<VehiclesPage />)
    await user.click(await screen.findByRole('button', { name: 'Thêm xe' }))
    await user.type(screen.getByLabelText('Tên xe *'), 'Xe')
    await user.click(screen.getByRole('button', { name: 'Lưu' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('year: Input should be less than or equal to 2100')
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Lưu' })).toBeInTheDocument() // form kept open
  })

  it('edits a vehicle with PATCH', async () => {
    const backend = fakeBackend([vehicle()])
    const user = userEvent.setup()
    render(<VehiclesPage />)
    await user.click(await screen.findByRole('button', { name: 'Sửa' }))
    const name = screen.getByLabelText('Tên xe *')
    expect(name).toHaveValue('Xe gia đình')
    await user.clear(name)
    await user.type(name, 'Xe đi làm')
    await user.click(screen.getByRole('button', { name: 'Lưu' }))
    expect(await screen.findByRole('status')).toHaveTextContent('Đã lưu thay đổi')
    const patch = backend.calls.find((c) => c.method === 'PATCH')!
    expect(patch.url).toBe(`/api/vehicles/${vehicle().id}`)
    expect(patch.body).toMatchObject({ display_name: 'Xe đi làm' })
    expect(await screen.findByText('Xe đi làm')).toBeInTheDocument()
  })

  it('deletes only after explicit confirmation', async () => {
    const backend = fakeBackend([vehicle()])
    const user = userEvent.setup()
    render(<VehiclesPage />)
    await user.click(await screen.findByRole('button', { name: 'Xóa' }))
    expect(backend.calls.some((c) => c.method === 'DELETE')).toBe(false)

    await user.click(screen.getByRole('button', { name: 'Giữ lại' }))
    expect(backend.calls.some((c) => c.method === 'DELETE')).toBe(false)

    await user.click(screen.getByRole('button', { name: 'Xóa' }))
    await user.click(screen.getByRole('button', { name: 'Xác nhận xóa' }))
    expect(await screen.findByRole('status')).toHaveTextContent('Đã xóa xe “Xe gia đình”.')
    const del = backend.calls.find((c) => c.method === 'DELETE')!
    expect(del.url).toBe(`/api/vehicles/${vehicle().id}?confirm=true`)
    await waitFor(() => expect(screen.getByText(/Chưa có xe nào/)).toBeInTheDocument())
  })

  it.each([
    [401, 'AURA_DEV_PRINCIPAL_ENABLED=true'],
    [503, 'Cơ sở dữ liệu chưa sẵn sàng'],
  ])('explains a %s error when loading', async (status, text) => {
    vi.stubGlobal('fetch', vi.fn(async () => jsonResponse({ detail: 'x' }, status)))
    render(<VehiclesPage />)
    expect(await screen.findByRole('alert')).toHaveTextContent(text)
    expect(screen.getByRole('button', { name: 'Thêm xe' })).toBeDisabled()
  })
})

describe('VehiclesPage → active vehicle', () => {
  const A = vehicle({ id: 'a', display_name: 'Xe A' })
  const B = vehicle({ id: 'b', display_name: 'Xe B' })

  it('selects a vehicle as active only after the backend confirms', async () => {
    const backend = fakeBackend([A, B])
    const onActiveChange = vi.fn()
    const user = userEvent.setup()
    render(<VehiclesPage onActiveChange={onActiveChange} />)
    const itemB = (await screen.findByText('Xe B')).closest('li')!
    expect(screen.queryByTestId('active-badge')).not.toBeInTheDocument()

    await user.click(within(itemB).getByRole('button', { name: 'Chọn làm xe hoạt động' }))

    expect(await screen.findByRole('status')).toHaveTextContent('Đã chọn “Xe B” làm xe hoạt động.')
    expect(backend.calls).toContainEqual({ method: 'POST', url: '/api/vehicles/b/activate', body: undefined })
    expect(onActiveChange).toHaveBeenCalledTimes(1)
    const refreshedB = screen.getByText('Xe B').closest('li')!
    expect(within(refreshedB).getByTestId('active-badge')).toHaveTextContent('Đang hoạt động')
    expect(refreshedB).toHaveAttribute('aria-current', 'true')
    expect(screen.getAllByTestId('active-badge')).toHaveLength(1)
  })

  it('switching the active vehicle moves the badge', async () => {
    fakeBackend([{ ...A, is_active: true }, B])
    const user = userEvent.setup()
    render(<VehiclesPage />)
    const itemB = (await screen.findByText('Xe B')).closest('li')!
    await user.click(within(itemB).getByRole('button', { name: 'Chọn làm xe hoạt động' }))
    await waitFor(() =>
      expect(within(screen.getByText('Xe B').closest('li')!).queryByTestId('active-badge')).toBeInTheDocument(),
    )
    expect(within(screen.getByText('Xe A').closest('li')!).queryByTestId('active-badge')).not.toBeInTheDocument()
  })

  it('deactivates the active vehicle', async () => {
    const backend = fakeBackend([{ ...A, is_active: true }])
    const user = userEvent.setup()
    render(<VehiclesPage />)
    await user.click(await screen.findByRole('button', { name: 'Bỏ chọn hoạt động' }))
    expect(await screen.findByRole('status')).toHaveTextContent('Đã bỏ chọn “Xe A”')
    expect(backend.calls.at(-2)).toEqual({ method: 'POST', url: '/api/vehicles/a/deactivate', body: undefined })
    expect(screen.queryByTestId('active-badge')).not.toBeInTheDocument()
  })

  it('shows the error and no success when activation fails', async () => {
    const backend = fakeBackend([A])
    const onActiveChange = vi.fn()
    const user = userEvent.setup()
    render(<VehiclesPage onActiveChange={onActiveChange} />)
    backend.failNext(jsonResponse({ detail: 'Vehicle not found' }, 404))
    await user.click(await screen.findByRole('button', { name: 'Chọn làm xe hoạt động' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Không tìm thấy xe')
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
    expect(onActiveChange).not.toHaveBeenCalled()
    expect(screen.queryByTestId('active-badge')).not.toBeInTheDocument()
  })

  it('explains that a vehicle with action history is kept, not deleted', async () => {
    const backend = fakeBackend([A])
    const user = userEvent.setup()
    render(<VehiclesPage />)
    await user.click(await screen.findByRole('button', { name: 'Xóa' }))
    backend.failNext(jsonResponse({ detail: 'This vehicle has action history and cannot be deleted.' }, 409))
    await user.click(screen.getByRole('button', { name: 'Xác nhận xóa' }))
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('đã có lịch sử hành động nên không thể xóa')
    expect(alert).toHaveTextContent('Bỏ chọn hoạt động')
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
    expect(screen.getByText('Xe A')).toBeInTheDocument()
  })
})

describe('VehiclesPage → control panel', () => {
  it('opens the simulated control panel for a vehicle', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input)
        if (url.endsWith('/status')) return jsonResponse(makeStatus())
        if (url.includes('/actions')) return jsonResponse({ items: [], total: 0, limit: 10, offset: 0 })
        return jsonResponse({ items: [vehicle()], total: 1, limit: 100, offset: 0 })
      }),
    )
    const user = userEvent.setup()
    render(<VehiclesPage />)
    await user.click(await screen.findByRole('button', { name: 'Điều khiển' }))
    expect(screen.getByRole('heading', { name: /Điều khiển: Xe gia đình/ })).toBeInTheDocument()
    expect(await screen.findByTestId('climate-power')).toHaveTextContent('Đang tắt')
    await user.click(screen.getByRole('button', { name: 'Đóng' }))
    expect(screen.queryByTestId('climate-power')).not.toBeInTheDocument()
  })
})
