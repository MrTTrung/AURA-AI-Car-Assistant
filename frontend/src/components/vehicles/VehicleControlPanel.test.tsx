import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { jsonResponse, makeStatus } from '../../test/fixtures'
import type { VehicleAction } from '../../types/action'
import type { VehicleProfile } from '../../types/profile'
import type { VehicleStatus } from '../../types/vehicle'
import { VehicleControlPanel } from './VehicleControlPanel'

const VEHICLE: VehicleProfile = {
  id: 'veh-1',
  display_name: 'Xe gia đình',
  make: null,
  model: null,
  year: null,
  fuel_type: 'GASOLINE',
  tank_capacity_l: null,
  battery_capacity_kwh: null,
  adapter_type: 'SIMULATOR',
  connection_status: 'CONNECTED',
  is_active: false,
  created_at: '2026-12-14T08:00:00Z',
  updated_at: '2026-12-14T08:00:00Z',
}

function record(over: Partial<VehicleAction>): VehicleAction {
  return {
    id: crypto.randomUUID(),
    vehicle_id: VEHICLE.id,
    action: 'CLIMATE_ON',
    parameters: {},
    adapter_type: 'SIMULATOR',
    status: 'SUCCESS',
    result: { state: { climate_power: true, climate_target_c: 24, media_volume: 10, media_muted: false } },
    correlation_id: 'cid-00000001',
    created_at: '2026-12-14T08:00:00Z',
    completed_at: '2026-12-14T08:00:00Z',
    ...over,
  }
}

interface Comfort {
  climate_power: boolean
  climate_target_c: number
  media_volume: number
  media_muted: boolean
}

/** Stateful fake of the backend for one vehicle. */
function fakeBackend(opts: { connection?: VehicleStatus['connection']; history?: VehicleAction[] } = {}) {
  const comfort: Comfort = { climate_power: false, climate_target_c: 24, media_volume: 10, media_muted: false }
  let connection = opts.connection ?? 'CONNECTED'
  const history: VehicleAction[] = [...(opts.history ?? [])]
  const posts: { url: string; body: unknown }[] = []
  let gate: Promise<void> | null = null
  let nextActionResponse: (() => Response) | null = null

  const status = (): VehicleStatus => {
    const s = makeStatus(connection)
    for (const [k, v] of Object.entries(comfort)) {
      const f = s.fields[k as keyof Comfort]
      if (f.available) f.value = v
    }
    return s
  }

  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      const method = init?.method ?? 'GET'
      if (url.endsWith('/status')) return jsonResponse(status())
      if (url.includes('/actions') && method === 'GET')
        return jsonResponse({ items: [...history].reverse(), total: history.length, limit: 10, offset: 0 })
      if (url.endsWith('/connect')) {
        connection = 'CONNECTED'
        return jsonResponse({ ...VEHICLE, connection_status: 'CONNECTED' })
      }
      if (url.endsWith('/disconnect')) {
        connection = 'DISCONNECTED'
        return jsonResponse({ ...VEHICLE, connection_status: 'DISCONNECTED' })
      }
      if (url.endsWith('/actions') && method === 'POST') {
        const body = JSON.parse(String(init?.body)) as { action: string; parameters: Record<string, number> }
        posts.push({ url, body })
        if (gate) await gate
        if (nextActionResponse) {
          const r = nextActionResponse
          nextActionResponse = null
          return r()
        }
        const p = body.parameters
        switch (body.action) {
          case 'CLIMATE_ON': comfort.climate_power = true; break
          case 'CLIMATE_OFF': comfort.climate_power = false; break
          case 'CLIMATE_SET_TEMPERATURE': comfort.climate_target_c = p.temperature_c; break
          case 'MEDIA_SET_VOLUME': comfort.media_volume = p.volume; break
          case 'MEDIA_VOLUME_UP': comfort.media_volume += p.step; break
          case 'MEDIA_VOLUME_DOWN': comfort.media_volume -= p.step; break
          case 'MEDIA_MUTE': comfort.media_muted = true; break
          case 'MEDIA_UNMUTE': comfort.media_muted = false; break
        }
        const rec = record({ action: body.action, parameters: p, result: { state: { ...comfort } } })
        history.push(rec)
        return jsonResponse(rec, 201)
      }
      return jsonResponse({ detail: 'unexpected' }, 500)
    }),
  )

  return {
    posts,
    comfort,
    hold() {
      let release!: () => void
      gate = new Promise<void>((r) => (release = r))
      return () => {
        gate = null
        release()
      }
    },
    failNextAction(make: () => Response, recorded?: VehicleAction) {
      nextActionResponse = () => {
        if (recorded) history.push(recorded)
        return make()
      }
    },
  }
}

const renderPanel = () => render(<VehicleControlPanel vehicle={VEHICLE} onClose={() => {}} />)

describe('VehicleControlPanel', () => {
  it('renders climate and media controls from backend state with SIMULATOR warning', async () => {
    fakeBackend()
    renderPanel()
    expect(await screen.findByTestId('climate-power')).toHaveTextContent('Đang tắt')
    expect(screen.getByTestId('climate-target')).toHaveTextContent('24 °C')
    expect(screen.getByTestId('media-volume')).toHaveTextContent('Âm lượng 10')
    expect(screen.getByRole('slider', { name: 'Âm lượng' })).toHaveValue('10')
    expect(screen.getByRole('button', { name: 'Tắt tiếng' })).toBeEnabled()
    const note = screen.getByRole('note')
    expect(note).toHaveTextContent('SIMULATOR')
    expect(note).toHaveTextContent('không điều khiển xe thật')
  })

  it('shows the empty history state', async () => {
    fakeBackend()
    renderPanel()
    expect(await screen.findByText('Chưa có hành động nào.')).toBeInTheDocument()
  })

  it('renders SUCCESS, FAILED and REJECTED history entries', async () => {
    fakeBackend({
      history: [
        record({ action: 'CLIMATE_ON' }),
        record({ action: 'MEDIA_MUTE', status: 'FAILED', result: { reason_code: 'ADAPTER_UNAVAILABLE', message: 'Vehicle adapter is not connected.' } }),
        record({ action: 'BRAKE', status: 'REJECTED', result: { reason_code: 'SAFETY_CRITICAL_FORBIDDEN', message: 'Safety-critical vehicle controls are never supported.' } }),
      ],
    })
    renderPanel()
    const list = await screen.findByRole('list', { name: 'Hành động gần nhất' })
    const items = within(list).getAllByRole('listitem')
    expect(items).toHaveLength(3)
    expect(items[0]).toHaveTextContent('BRAKE')
    expect(items[0]).toHaveTextContent('Bị từ chối')
    expect(items[0]).toHaveTextContent('Điều khiển an toàn không được hỗ trợ')
    expect(items[1]).toHaveTextContent('Tắt tiếng')
    expect(items[1]).toHaveTextContent('Thất bại')
    expect(items[1]).toHaveTextContent('Xe chưa kết nối')
    expect(items[2]).toHaveTextContent('Bật điều hòa')
    expect(items[2]).toHaveTextContent('Thành công')
    expect(items[2]).toHaveTextContent('Điều hòa bật · 24 °C')
  })

  it('disables controls while sending and reports success only after the backend confirms', async () => {
    const backend = fakeBackend()
    const user = userEvent.setup()
    renderPanel()
    const toggle = await screen.findByRole('button', { name: 'Bật điều hòa' })
    const release = backend.hold()
    await user.click(toggle)

    // Loading: request in flight, nothing claimed yet.
    expect(screen.getByRole('region', { name: /Điều khiển/ })).toHaveAttribute('aria-busy', 'true')
    expect(screen.getByRole('button', { name: 'Bật điều hòa' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Tăng nhiệt độ' })).toBeDisabled()
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
    expect(screen.getByTestId('climate-power')).toHaveTextContent('Đang tắt')

    await act(async () => release())
    expect(await screen.findByRole('status')).toHaveTextContent('Đã thực hiện: Bật điều hòa.')
    expect(screen.getByTestId('climate-power')).toHaveTextContent('Đang bật')
    expect(backend.posts[0].body).toEqual({ action: 'CLIMATE_ON', parameters: {} })
  })

  it('shows the rejection and keeps the backend state when an action fails', async () => {
    const backend = fakeBackend()
    const user = userEvent.setup()
    renderPanel()
    await screen.findByTestId('climate-target')
    const rejected = record({
      action: 'CLIMATE_SET_TEMPERATURE',
      status: 'REJECTED',
      result: { reason_code: 'OUT_OF_RANGE', message: 'temperature_c must be between 16 and 30 °C.' },
    })
    backend.failNextAction(
      () => jsonResponse({ detail: 'temperature_c must be between 16 and 30 °C.', correlation_id: 'x', action: rejected }, 422),
      rejected,
    )
    await user.click(screen.getByRole('button', { name: 'Tăng nhiệt độ' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('temperature_c must be between 16 and 30')
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
    expect(screen.getByTestId('climate-target')).toHaveTextContent('24 °C') // unchanged
    const list = await screen.findByRole('list', { name: 'Hành động gần nhất' })
    expect(list).toHaveTextContent('Bị từ chối')
    expect(list).toHaveTextContent('Giá trị ngoài giới hạn an toàn')
  })

  it('reports an adapter failure (503) without claiming success', async () => {
    const backend = fakeBackend()
    const user = userEvent.setup()
    renderPanel()
    backend.failNextAction(() =>
      jsonResponse({ detail: 'Vehicle adapter is not connected.', correlation_id: 'x', action: record({ status: 'FAILED' }) }, 503),
    )
    await user.click(await screen.findByRole('button', { name: 'Tắt tiếng' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Vehicle adapter is not connected.')
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Tắt tiếng' })).toBeInTheDocument() // still unmuted
  })

  it('sends the right parameters for temperature, volume steps and the slider', async () => {
    const backend = fakeBackend()
    const user = userEvent.setup()
    renderPanel()
    await user.click(await screen.findByRole('button', { name: 'Tăng nhiệt độ' }))
    await waitFor(() => expect(screen.getByTestId('climate-target')).toHaveTextContent('24,5 °C'))
    await user.click(screen.getByRole('button', { name: 'Giảm âm lượng' }))
    await waitFor(() => expect(screen.getByTestId('media-volume')).toHaveTextContent('Âm lượng 5'))

    const slider = screen.getByRole('slider', { name: 'Âm lượng' })
    fireEvent.change(slider, { target: { value: '98' } })
    fireEvent.pointerUp(slider)
    await waitFor(() => expect(screen.getByTestId('media-volume')).toHaveTextContent('Âm lượng 98'))
    await user.click(screen.getByRole('button', { name: 'Tăng âm lượng' }))
    await waitFor(() => expect(screen.getByTestId('media-volume')).toHaveTextContent('Âm lượng 100'))
    expect(screen.getByRole('button', { name: 'Tăng âm lượng' })).toBeDisabled()

    expect(backend.posts.map((p) => p.body)).toEqual([
      { action: 'CLIMATE_SET_TEMPERATURE', parameters: { temperature_c: 24.5 } },
      { action: 'MEDIA_VOLUME_DOWN', parameters: { step: 5 } },
      { action: 'MEDIA_SET_VOLUME', parameters: { volume: 98 } },
      { action: 'MEDIA_VOLUME_UP', parameters: { step: 2 } }, // never asks beyond 100
    ])
  })

  it('disables controls and shows no values when disconnected, and can reconnect', async () => {
    fakeBackend({ connection: 'DISCONNECTED' })
    const user = userEvent.setup()
    renderPanel()
    expect(await screen.findByTestId('control-connection')).toHaveTextContent('Chưa kết nối')
    expect(screen.getByTestId('climate-power')).toHaveTextContent('—')
    expect(screen.getByTestId('media-volume')).toHaveTextContent('—')
    expect(screen.getByRole('button', { name: 'Bật điều hòa' })).toBeDisabled()
    expect(screen.getByRole('slider', { name: 'Âm lượng' })).toBeDisabled()

    await user.click(screen.getByRole('button', { name: 'Kết nối' }))
    expect(await screen.findByRole('status')).toHaveTextContent('Đã kết nối simulator.')
    expect(screen.getByTestId('climate-power')).toHaveTextContent('Đang tắt')
  })

  it('shows an error state when status cannot be loaded', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => jsonResponse({ detail: 'Database unavailable', correlation_id: 'x' }, 503)))
    renderPanel()
    expect(await screen.findByText(/Không đọc được trạng thái xe: Cơ sở dữ liệu chưa sẵn sàng/)).toBeInTheDocument()
    expect(screen.getByText(/Không tải được lịch sử/)).toBeInTheDocument()
    expect(screen.queryByTestId('climate-power')).not.toBeInTheDocument()
  })
})
