import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { jsonResponse, makeProfile } from '../test/fixtures'
import type { Reminder } from '../types/reminder'
import { UpcomingReminders } from './UpcomingReminders'

// 10:00 on 15/12/2026 in Vietnam (03:00 UTC). Only Date is faked: timers stay real.
const NOW = new Date('2026-12-15T03:00:00Z')

function reminder(over: Partial<Reminder>): Reminder {
  return {
    id: 'r',
    vehicle_id: null,
    title: 'Nhắc',
    description: null,
    reminder_type: 'GENERAL',
    remind_at: '2026-12-20T03:00:00Z',
    status: 'PENDING',
    completed_at: null,
    created_at: '2026-12-14T08:00:00Z',
    updated_at: '2026-12-14T08:00:00Z',
    is_overdue: false,
    ...over,
  }
}

const CAR = makeProfile({ id: 'car-1', display_name: 'Xe gia đình' })

function stub(reminders: Reminder[] | (() => Response), vehicles: () => Response = () =>
  jsonResponse({ items: [CAR], total: 1, limit: 100, offset: 0 })) {
  const fn = vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input)
    if (url.startsWith('/api/vehicles')) return vehicles()
    if (typeof reminders === 'function') return reminders()
    return jsonResponse({ items: reminders, total: reminders.length, limit: 5, offset: 0 })
  })
  vi.stubGlobal('fetch', fn)
  return fn
}

const titles = () =>
  within(screen.getByRole('list', { name: 'Nhắc nhở đang chờ' }))
    .getAllByRole('button')
    .map((b) => b.querySelector('.upcoming-title')?.textContent)

describe('UpcomingReminders', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(NOW)
  })
  afterEach(() => {
    vi.useRealTimers()
  })

  it('asks the API for the next 5 PENDING reminders', async () => {
    const fetchMock = stub([])
    render(<UpcomingReminders onViewAll={() => {}} onOpen={() => {}} />)
    await screen.findByText('Không có nhắc nhở nào đang chờ.')
    const url = fetchMock.mock.calls.map(([u]) => String(u)).find((u) => u.startsWith('/api/reminders'))!
    const q = new URL(url, 'http://x').searchParams
    expect([q.get('status'), q.get('limit')]).toEqual(['PENDING', '5'])
  })

  it('labels overdue, today and upcoming reminders, in Vietnam time, with type and vehicle', async () => {
    stub([
      reminder({ id: 'a', title: 'Trễ', remind_at: '2026-12-15T01:00:00Z', is_overdue: true }),
      reminder({ id: 'b', title: 'Chiều nay', remind_at: '2026-12-15T08:00:00Z', reminder_type: 'MAINTENANCE', vehicle_id: 'car-1' }),
      // 23:30 VN today = 16:30 UTC; next day VN 00:30 = 17:30 UTC
      reminder({ id: 'c', title: 'Tối nay', remind_at: '2026-12-15T16:30:00Z' }),
      reminder({ id: 'd', title: 'Sau nửa đêm', remind_at: '2026-12-15T17:30:00Z' }),
    ])
    render(<UpcomingReminders onViewAll={() => {}} onOpen={() => {}} />)
    const item = async (name: string) => (await screen.findByRole('button', { name: `Mở nhắc nhở ${name}` }))
    expect(await item('Trễ')).toHaveTextContent('Quá hạn')
    const today = await item('Chiều nay')
    expect(today).toHaveTextContent('Hôm nay')
    expect(today).toHaveTextContent('15:00 15/12/2026')
    expect(today).toHaveTextContent('Bảo dưỡng xe')
    await waitFor(() => expect(today).toHaveTextContent('Xe gia đình'))
    expect(await item('Tối nay')).toHaveTextContent('Hôm nay')
    const tomorrow = await item('Sau nửa đêm')
    expect(tomorrow).toHaveTextContent('Sắp đến hạn')
    expect(tomorrow).toHaveTextContent('00:30 16/12/2026')
  })

  it('sorts by remind_at, shows at most 5 and only PENDING', async () => {
    stub([
      reminder({ id: '6', title: 'F', remind_at: '2026-12-26T03:00:00Z' }),
      reminder({ id: '3', title: 'C', remind_at: '2026-12-23T03:00:00Z' }),
      reminder({ id: '1', title: 'A', remind_at: '2026-12-21T03:00:00Z' }),
      reminder({ id: 'x', title: 'Done', remind_at: '2026-12-15T05:00:00Z', status: 'COMPLETED' }),
      reminder({ id: '5', title: 'E', remind_at: '2026-12-25T03:00:00Z' }),
      reminder({ id: '2', title: 'B', remind_at: '2026-12-22T03:00:00Z' }),
      reminder({ id: '4', title: 'D', remind_at: '2026-12-24T03:00:00Z' }),
    ])
    render(<UpcomingReminders onViewAll={() => {}} onOpen={() => {}} />)
    await screen.findByRole('list', { name: 'Nhắc nhở đang chờ' })
    expect(titles()).toEqual(['A', 'B', 'C', 'D', 'E'])
  })

  it('shows loading, then the empty state', async () => {
    stub([])
    render(<UpcomingReminders onViewAll={() => {}} onOpen={() => {}} />)
    expect(screen.getByText('Đang tải nhắc nhở…')).toBeInTheDocument()
    expect(await screen.findByText('Không có nhắc nhở nào đang chờ.')).toBeInTheDocument()
  })

  it('still lists reminders when vehicle names cannot be loaded', async () => {
    stub([reminder({ title: 'Có xe', vehicle_id: 'car-1' })], () => jsonResponse({ detail: 'x' }, 503))
    render(<UpcomingReminders onViewAll={() => {}} onOpen={() => {}} />)
    const b = await screen.findByRole('button', { name: 'Mở nhắc nhở Có xe' })
    expect(b).not.toHaveTextContent('Xe gia đình')
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('shows an error without stale data and recovers on retry', async () => {
    let fail = true
    stub(() =>
      fail
        ? jsonResponse({ detail: 'Database unavailable' }, 503)
        : jsonResponse({ items: [reminder({ title: 'Mới' })], total: 1, limit: 5, offset: 0 }),
    )
    const user = userEvent.setup()
    render(<UpcomingReminders onViewAll={() => {}} onOpen={() => {}} />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Không tải được nhắc nhở')
    expect(screen.queryByRole('list', { name: 'Nhắc nhở đang chờ' })).not.toBeInTheDocument()
    fail = false
    await user.click(screen.getByRole('button', { name: 'Thử lại' }))
    expect(await screen.findByRole('button', { name: 'Mở nhắc nhở Mới' })).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('calls back for "Xem tất cả" and for opening a reminder', async () => {
    stub([reminder({ id: 'r9', title: 'Mở tôi' })])
    const onViewAll = vi.fn()
    const onOpen = vi.fn()
    const user = userEvent.setup()
    render(<UpcomingReminders onViewAll={onViewAll} onOpen={onOpen} />)
    await user.click(await screen.findByRole('button', { name: 'Mở nhắc nhở Mở tôi' }))
    expect(onOpen).toHaveBeenCalledWith('r9')
    await user.click(screen.getByRole('button', { name: 'Xem tất cả' }))
    expect(onViewAll).toHaveBeenCalledTimes(1)
  })
})
