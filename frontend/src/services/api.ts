import type { ActionList, VehicleAction } from '../types/action'
import type { VehicleCreate, VehicleList, VehicleProfile, VehicleUpdate } from '../types/profile'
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
      detail = formatDetail((await response.json()) as { detail?: unknown }) ?? detail
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(detail, response.status, correlationId)
  }
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

interface ValidationIssue {
  loc?: unknown[]
  msg?: string
}

/** FastAPI errors: `detail` is a string, or a list of validation issues. */
function formatDetail(body: { detail?: unknown }): string | null {
  if (typeof body.detail === 'string') return body.detail
  if (Array.isArray(body.detail)) {
    return (body.detail as ValidationIssue[])
      .map((issue) => {
        const field = (issue.loc ?? []).filter((p) => p !== 'body').join('.')
        return field ? `${field}: ${issue.msg ?? 'invalid'}` : (issue.msg ?? 'invalid')
      })
      .join('; ')
  }
  return null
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

  listVehicles: (limit = 100, offset = 0) =>
    request<VehicleList>(`/api/vehicles?limit=${limit}&offset=${offset}`),
  createVehicle: (data: VehicleCreate) =>
    request<VehicleProfile>('/api/vehicles', { method: 'POST', body: JSON.stringify(data) }),
  updateVehicle: (id: string, data: VehicleUpdate) =>
    request<VehicleProfile>(`/api/vehicles/${encodeURIComponent(id)}`, {
      method: 'PATCH',
      body: JSON.stringify(data),
    }),
  deleteVehicle: (id: string) =>
    request<void>(`/api/vehicles/${encodeURIComponent(id)}?confirm=true`, { method: 'DELETE' }),

  vehicleStatus: (id: string) => request<VehicleStatus>(`/api/vehicles/${encodeURIComponent(id)}/status`),
  connectVehicle: (id: string) =>
    request<VehicleProfile>(`/api/vehicles/${encodeURIComponent(id)}/connect`, { method: 'POST' }),
  disconnectVehicle: (id: string) =>
    request<VehicleProfile>(`/api/vehicles/${encodeURIComponent(id)}/disconnect`, { method: 'POST' }),
  /** Ownership, status and adapter are decided by the server: only action + parameters are sent. */
  performAction: (id: string, action: string, parameters: Record<string, number> = {}) =>
    request<VehicleAction>(`/api/vehicles/${encodeURIComponent(id)}/actions`, {
      method: 'POST',
      body: JSON.stringify({ action, parameters }),
    }),
  listActions: (id: string, limit = 10) =>
    request<ActionList>(`/api/vehicles/${encodeURIComponent(id)}/actions?limit=${limit}`),
}
