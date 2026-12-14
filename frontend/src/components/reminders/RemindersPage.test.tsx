import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { jsonResponse, makeProfile } from '../../test/fixtures'
import type { Reminder } from '../../types/reminder'
import { RemindersPage } from './RemindersPage'

const HOUR = 3600 * 1000
const iso = (ms: number) => new Date(ms).toISOString()

function reminder(over: Partial<Reminder> = {}): Reminder {
  return {
    id: 'r1',
    vehicle_id: null,
    title: 'Thay dầu',
    description: null,
    reminder_type: 'MAINTENANCE',
    remind_at: iso(Date.now() + 48 * HOUR),
    status: 'PENDING',
    completed_at: null,
    created_at: '2026-12-14T08:00:00Z',
    updated_at: '2026-12-14T08:00:00Z',
    is_overdue: false,
    ...over,
  }
}

interface Call {
  method: string
  url: string
  body: unknown
}

const CAR = makeProfile({ id: 'car-1', display_name: 'Xe gia đình' })

/** Minimal in-memory backend for /api/reminders (+ vehicle list). */
function fakeBackend(initial: Reminder[] = []) {
  let items = [...initial]
  const calls: Call[] = []
  const failures: Response[] = []
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = init?.method ?? 'GET'
    const body = init?.body ? JSON.parse(String(init.body)) : undefined
    calls.push({ method, url, body })
    if (url.startsWith('/api/vehicles')) return jsonResponse({ items: [CAR], total: 1, limit: 100, offset: 0 })
    const failure = failures.shift()
    if (failure) return failure
    const id = url.match(/\/api\/reminders\/([^/?]+)/)?.[1]
    if (method === 'GET') {
      const q = new URL(url, 'http://x').searchParams
      const list = items.filter(
        (r) =>
          (!q.get('status') || r.status === q.get('status')) &&
          (!q.get('reminder_type') || r.reminder_type === q.get('reminder_type')) &&
          (q.get('due') !== 'overdue' || r.is_overdue),
      )
      return jsonResponse({ items: list, total: list.length, limit: 100, offset: 0 })
    }
    if (method === 'POST' && !id) {
      const created = reminder({ ...body, id: `r${items.length + 10}`, remind_at: new Date(body.remind_at).toISOString() })
      items = [...items, created]
      return jsonResponse(created, 201)
    }
    if (method === 'POST' && url.endsWith('/complete')) {
      items = items.map((r) => (r.id === id ? { ...r, status: 'COMPLETED', completed_at: iso(Date.now()), is_overdue: false } : r))
      return jsonResponse(items.find((r) => r.id === id))
    }
    if (method === 'PATCH') {
      items = items.map((r) => (r.id === id ? { ...r, ...body } : r))
      return jsonResponse(items.find((r) => r.id === id))
    }
    if (method === 'DELETE') {
      items = items.filter((r) => r.id !== id)
      return new Response(null, { status: 204 })
    }
    return jsonResponse({ detail: 'unexpected' }, 500)
  })
  vi.stubGlobal('fetch', fn)
  return {
    calls,
    writes: () => calls.filter((c) => c.method !== 'GET'),
    failNext: (r: Response) => failures.push(r),
  }
}

describe('RemindersPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('lists reminders from the API in Vietnam time with type, vehicle and due badges', async () => {
    fakeBackend([
      reminder({ id: 'a', title: 'Đăng kiểm', reminder_type: 'DOCUMENT', remind_at: '2026-12-15T01:00:00Z', vehicle_id: 'car-1' }),
      reminder({ id: 'b', title: 'Trễ hẹn', remind_at: iso(Date.now() - 3 * HOUR), is_overdue: true }),
      reminder({ id: 'c', title: 'Sắp tới', remind_at: iso(Date.now() + 2 * HOUR) }),
    ])
    render(<RemindersPage />)
    const a = (await screen.findByText('Đăng kiểm')).closest('li')!
    expect(a).toHaveTextContent('08:00 15/12/2026')
    expect(a).toHaveTextContent('Giấy tờ / đăng kiểm')
    await waitFor(() => expect(a).toHaveTextContent('Xe gia đình'))
    const late = screen.getByText('Trễ hẹn').closest('li')!
    expect(within(late).getByText('Quá hạn')).toBeInTheDocument()
    expect(within(late).queryByText('Sắp đến hạn')).not.toBeInTheDocument()
    const soon = screen.getByText('Sắp tới').closest('li')!
    expect(within(soon).getByText('Sắp đến hạn')).toBeInTheDocument()
    expect(within(soon).queryByText('Quá hạn')).not.toBeInTheDocument()
  })

  it('shows loading, then the empty state', async () => {
    fakeBackend([])
    render(<RemindersPage />)
    expect(screen.getByText('Đang tải nhắc nhở…')).toBeInTheDocument()
    expect(await screen.findByText(/Chưa có nhắc nhở nào/)).toBeInTheDocument()
  })

  it('creates a reminder with an explicit +07:00 offset and reports success only after the backend', async () => {
    const backend = fakeBackend([])
    const user = userEvent.setup()
    render(<RemindersPage />)
    await user.click(await screen.findByRole('button', { name: 'Thêm nhắc nhở' }))
    await user.type(screen.getByLabelText('Tiêu đề *'), '  Rửa xe  ')
    await user.type(screen.getByLabelText(/Thời gian nhắc/), '2030-01-02T08:30')
    await user.selectOptions(screen.getByLabelText('Loại nhắc nhở'), 'MAINTENANCE')
    await waitFor(() => expect(screen.getByRole('option', { name: 'Xe gia đình' })).toBeInTheDocument())
    await user.selectOptions(screen.getByLabelText('Xe liên quan'), 'car-1')
    await user.click(screen.getByRole('button', { name: 'Lưu' }))

    expect(await screen.findByRole('status')).toHaveTextContent('Đã tạo nhắc nhở.')
    expect(backend.writes()).toEqual([
      {
        method: 'POST',
        url: '/api/reminders',
        body: {
          title: 'Rửa xe',
          description: null,
          reminder_type: 'MAINTENANCE',
          remind_at: '2030-01-02T08:30:00+07:00',
          vehicle_id: 'car-1',
        },
      },
    ])
    expect(await screen.findByText('Rửa xe')).toBeInTheDocument()
  })

  it('validates locally without calling the API', async () => {
    const backend = fakeBackend([])
    const user = userEvent.setup()
    render(<RemindersPage />)
    await user.click(await screen.findByRole('button', { name: 'Thêm nhắc nhở' }))
    await user.click(screen.getByRole('button', { name: 'Lưu' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Vui lòng nhập tiêu đề')
    await user.type(screen.getByLabelText('Tiêu đề *'), 'X')
    await user.click(screen.getByRole('button', { name: 'Lưu' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Vui lòng chọn ngày và giờ')
    expect(backend.writes()).toEqual([])
  })

  it('shows backend validation errors and does not claim success', async () => {
    const backend = fakeBackend([])
    const user = userEvent.setup()
    render(<RemindersPage />)
    await user.click(await screen.findByRole('button', { name: 'Thêm nhắc nhở' }))
    await user.type(screen.getByLabelText('Tiêu đề *'), 'Cũ')
    await user.type(screen.getByLabelText(/Thời gian nhắc/), '2020-01-01T08:00')
    backend.failNext(jsonResponse({ detail: 'remind_at must not be in the past' }, 422))
    await user.click(screen.getByRole('button', { name: 'Lưu' }))
    expect(await screen.findByText('remind_at must not be in the past')).toBeInTheDocument()
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
    expect(screen.getByLabelText('Tiêu đề *')).toHaveValue('Cũ') // form kept for correction
  })

  it('edits by sending only the changed fields', async () => {
    const backend = fakeBackend([reminder({ id: 'r1', title: 'Cũ', remind_at: iso(Date.now() - HOUR), is_overdue: true })])
    const user = userEvent.setup()
    render(<RemindersPage />)
    const item = (await screen.findByText('Cũ')).closest('li')!
    await user.click(within(item).getByRole('button', { name: 'Sửa' }))
    const title = screen.getByLabelText('Tiêu đề *')
    await user.clear(title)
    await user.type(title, 'Mới')
    await user.click(screen.getByRole('button', { name: 'Lưu' }))
    expect(await screen.findByRole('status')).toHaveTextContent('Đã lưu thay đổi nhắc nhở.')
    expect(backend.writes()).toEqual([{ method: 'PATCH', url: '/api/reminders/r1', body: { title: 'Mới' } }])
  })

  it('completes, cancels and reopens through the API', async () => {
    const backend = fakeBackend([reminder({ id: 'r1', title: 'A' }), reminder({ id: 'r2', title: 'B' })])
    const user = userEvent.setup()
    render(<RemindersPage />)
    await user.click(within((await screen.findByText('A')).closest('li')!).getByRole('button', { name: 'Hoàn thành' }))
    expect(await screen.findByRole('status')).toHaveTextContent('Đã hoàn thành “A”.')
    expect(within(screen.getByText('A').closest('li')!).getByText('Đã hoàn thành')).toBeInTheDocument()

    await user.click(within(screen.getByText('B').closest('li')!).getByRole('button', { name: 'Hủy nhắc' }))
    await waitFor(() => expect(within(screen.getByText('B').closest('li')!).getByText('Đã hủy')).toBeInTheDocument())
    await user.click(within(screen.getByText('B').closest('li')!).getByRole('button', { name: 'Mở lại' }))
    await waitFor(() => expect(within(screen.getByText('B').closest('li')!).getByText('Đang chờ')).toBeInTheDocument())

    expect(backend.writes()).toEqual([
      { method: 'POST', url: '/api/reminders/r1/complete', body: undefined },
      { method: 'PATCH', url: '/api/reminders/r2', body: { status: 'CANCELLED' } },
      { method: 'PATCH', url: '/api/reminders/r2', body: { status: 'PENDING' } },
    ])
  })

  it('explains a 409 when completing a cancelled reminder', async () => {
    const backend = fakeBackend([reminder({ id: 'r1', title: 'A' })])
    const user = userEvent.setup()
    render(<RemindersPage />)
    backend.failNext(jsonResponse({ detail: 'A cancelled reminder cannot be completed' }, 409))
    await user.click(await screen.findByRole('button', { name: 'Hoàn thành' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Hãy mở lại trước')
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })

  it('deletes only after confirmation', async () => {
    const backend = fakeBackend([reminder({ id: 'r1', title: 'Xóa tôi' })])
    const user = userEvent.setup()
    render(<RemindersPage />)
    await user.click(await screen.findByRole('button', { name: 'Xóa' }))
    await user.click(screen.getByRole('button', { name: 'Giữ lại' }))
    expect(backend.writes()).toEqual([])
    await user.click(screen.getByRole('button', { name: 'Xóa' }))
    await user.click(screen.getByRole('button', { name: 'Xác nhận xóa' }))
    expect(await screen.findByRole('status')).toHaveTextContent('Đã xóa nhắc nhở “Xóa tôi”.')
    expect(backend.writes()).toEqual([{ method: 'DELETE', url: '/api/reminders/r1?confirm=true', body: undefined }])
    expect(screen.queryByText('Xóa tôi')).not.toBeInTheDocument()
  })

  it('filters by status, type and due date on the server', async () => {
    const backend = fakeBackend([
      reminder({ id: 'a', title: 'Trễ', is_overdue: true }),
      reminder({ id: 'b', title: 'Hẹn', reminder_type: 'APPOINTMENT' }),
    ])
    const user = userEvent.setup()
    render(<RemindersPage />)
    await screen.findByText('Hẹn')
    await user.selectOptions(screen.getByLabelText('Thời hạn'), 'overdue')
    await waitFor(() => expect(screen.queryByText('Hẹn')).not.toBeInTheDocument())
    expect(screen.getByText('Trễ')).toBeInTheDocument()
    await user.selectOptions(screen.getByLabelText('Loại'), 'APPOINTMENT')
    expect(await screen.findByText('Không có nhắc nhở nào khớp bộ lọc.')).toBeInTheDocument()
    await user.selectOptions(screen.getByLabelText('Trạng thái'), 'PENDING')
    const last = backend.calls.filter((c) => c.url.startsWith('/api/reminders')).at(-1)!
    const q = new URL(last.url, 'http://x').searchParams
    expect([q.get('due'), q.get('reminder_type'), q.get('status')]).toEqual(['overdue', 'APPOINTMENT', 'PENDING'])
  })

  it('clears the list and offers retry when the API fails', async () => {
    const backend = fakeBackend([reminder({ title: 'Cũ' })])
    const user = userEvent.setup()
    render(<RemindersPage />)
    await screen.findByText('Cũ')
    backend.failNext(jsonResponse({ detail: 'Database unavailable' }, 503))
    await user.selectOptions(screen.getByLabelText('Trạng thái'), 'COMPLETED')
    expect(await screen.findByRole('alert')).toHaveTextContent('Cơ sở dữ liệu chưa sẵn sàng')
    expect(screen.queryByText('Cũ')).not.toBeInTheDocument() // no stale data
    expect(screen.getByRole('button', { name: 'Thêm nhắc nhở' })).toBeDisabled()
    await user.click(screen.getByRole('button', { name: 'Thử lại' }))
    // Retry reloads with the current filter (COMPLETED): no match, error cleared.
    expect(await screen.findByText('Không có nhắc nhở nào khớp bộ lọc.')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})
