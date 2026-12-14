import type { HealthResponse, SimulatorMode, VehicleStatus } from '../types/vehicle'

// Empty base = same origin (Vite dev server proxies /api to the backend).
const API_BASE: string = import.meta.env.VITE_API_BASE_URL ?? ''
const DEFAULT_TIMEOUT_MS = 4000

export class ApiError extends Error {
  readonly status: number | null
  readonly correlationId: string | null

  constructor(message: string, status: number | null, correlationId: string | null = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.correlationId = correlationId
  }
}

async function request<T>(path: string, init: RequestInit = {}, timeoutMs = DEFAULT_TIMEOUT_MS): Promise<T> {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: { 'Content-Type': 'application/json', ...init.headers },
      signal: controller.signal,
    })
  } catch (err) {
    const aborted = err instanceof DOMException && err.name === 'AbortError'
    throw new ApiError(aborted ? 'Hết thời gian chờ máy chủ' : 'Không kết nối được máy chủ AURA', null)
  } finally {
    clearTimeout(timer)
  }
  const correlationId = response.headers.get('X-Correlation-ID')
  if (!response.ok) {
    let detail = `HTTP ${response.status}`
    try {
      const body = (await response.json()) as { detail?: unknown }
      if (typeof body.detail === 'string') detail = body.detail
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(detail, response.status, correlationId)
  }
  return (await response.json()) as T
}

export const api = {
  health: () => request<HealthResponse>('/api/health'),
  simulatorStatus: () => request<VehicleStatus>('/api/simulator/status'),
  simulatorConnect: () => request<VehicleStatus>('/api/simulator/connect', { method: 'POST' }),
  simulatorDisconnect: () => request<VehicleStatus>('/api/simulator/disconnect', { method: 'POST' }),
  simulatorFault: () => request<VehicleStatus>('/api/simulator/fault', { method: 'POST' }),
  simulatorReset: () => request<VehicleStatus>('/api/simulator/reset', { method: 'POST' }),
  simulatorMode: (mode: SimulatorMode) =>
    request<VehicleStatus>('/api/simulator/mode', { method: 'POST', body: JSON.stringify({ mode }) }),
}
