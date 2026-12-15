import type { ActionList, VehicleAction } from '../types/action'
import type { AssistantCommandResponse } from '../types/assistant'
import { parseAssistantResponse } from '../utils/assistantReply'
import type { ActiveVehicle, VehicleCreate, VehicleList, VehicleProfile, VehicleUpdate } from '../types/profile'
import type {
  Reminder,
  ReminderCreate,
  ReminderFilters,
  ReminderList,
  ReminderUpdate,
} from '../types/reminder'
import type { HealthResponse, SimulatorMode, VehicleStatus } from '../types/vehicle'

// Empty base = same origin (Vite dev server proxies /api to the backend).
const API_BASE: string = import.meta.env.VITE_API_BASE_URL ?? ''
const DEFAULT_TIMEOUT_MS = 4000
/**
 * The backend waits up to AURA_LLM_TIMEOUT (default 60 s) per local model call, and a
 * general question makes two calls: wait a little longer than 2 × 60 s.
 */
export const ASSISTANT_TIMEOUT_MS = 125_000
/** Client-side code: a 2xx response whose body does not match the assistant contract. */
export const INVALID_RESPONSE_CODE = 'invalid_response'

/** Codes for failures that happen before any HTTP response arrives. */
export const CLIENT_ERROR_CODES = {
  timeout: 'client_timeout',
  network: 'network_error',
  aborted: 'aborted',
} as const

// Machine-readable error codes sent by the backend look like `local_llm_timeout`.
const SERVER_CODE = /^[a-z][a-z0-9_]{0,63}$/

export class ApiError extends Error {
  readonly status: number | null
  readonly correlationId: string | null
  /** Backend `code` from the error body, or one of `CLIENT_ERROR_CODES` when no response arrived. */
  readonly code: string | null

  constructor(message: string, status: number | null, correlationId: string | null = null, code: string | null = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.correlationId = correlationId
    this.code = code
  }
}

/**
 * `init.signal` (optional) lets the caller cancel, e.g. when a screen closes; the
 * request is also aborted after `timeoutMs`.
 */
async function request<T>(path: string, init: RequestInit = {}, timeoutMs = DEFAULT_TIMEOUT_MS): Promise<T> {
  const { signal: callerSignal, ...rest } = init
  const controller = new AbortController()
  let timedOut = false
  const timer = setTimeout(() => {
    timedOut = true
    controller.abort()
  }, timeoutMs)
  const cancel = () => controller.abort()
  if (callerSignal?.aborted) controller.abort()
  callerSignal?.addEventListener('abort', cancel)
  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...rest,
      headers: { 'Content-Type': 'application/json', ...rest.headers },
      signal: controller.signal,
    })
  } catch (err) {
    const aborted = err instanceof DOMException && err.name === 'AbortError'
    if (aborted && !timedOut) throw new ApiError('Đã hủy yêu cầu', null, null, CLIENT_ERROR_CODES.aborted)
    throw aborted
      ? new ApiError('Hết thời gian chờ máy chủ', null, null, CLIENT_ERROR_CODES.timeout)
      : new ApiError('Không kết nối được máy chủ AURA', null, null, CLIENT_ERROR_CODES.network)
  } finally {
    clearTimeout(timer)
    callerSignal?.removeEventListener('abort', cancel)
  }
  const correlationId = response.headers.get('X-Correlation-ID')
  if (!response.ok) {
    let detail = `HTTP ${response.status}`
    let code: string | null = null
    try {
      const body = (await response.json()) as { detail?: unknown; code?: unknown }
      detail = formatDetail(body) ?? detail
      if (typeof body.code === 'string' && SERVER_CODE.test(body.code)) code = body.code
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(detail, response.status, correlationId, code)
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

  /** The server decides which vehicle is active for the authenticated user. */
  activeVehicle: () => request<ActiveVehicle>('/api/vehicles/active'),
  activateVehicle: (id: string) =>
    request<VehicleProfile>(`/api/vehicles/${encodeURIComponent(id)}/activate`, { method: 'POST' }),
  deactivateVehicle: (id: string) =>
    request<VehicleProfile>(`/api/vehicles/${encodeURIComponent(id)}/deactivate`, { method: 'POST' }),

  vehicleStatus: (id: string) => request<VehicleStatus>(`/api/vehicles/${encodeURIComponent(id)}/status`),
  connectVehicle: (id: string) =>
    request<VehicleProfile>(`/api/vehicles/${encodeURIComponent(id)}/connect`, { method: 'POST' }),
  disconnectVehicle: (id: string) =>
    request<VehicleProfile>(`/api/vehicles/${encodeURIComponent(id)}/disconnect`, { method: 'POST' }),
  /** SIMULATOR adapter only: drive/park the simulated vehicle. */
  setVehicleSimulatorMode: (id: string, mode: SimulatorMode) =>
    request<VehicleStatus>(`/api/vehicles/${encodeURIComponent(id)}/simulator/mode`, {
      method: 'POST',
      body: JSON.stringify({ mode }),
    }),
  /** Ownership, status and adapter are decided by the server: only action + parameters are sent. */
  performAction: (id: string, action: string, parameters: Record<string, number> = {}) =>
    request<VehicleAction>(`/api/vehicles/${encodeURIComponent(id)}/actions`, {
      method: 'POST',
      body: JSON.stringify({ action, parameters }),
    }),
  listActions: (id: string, limit = 10) =>
    request<ActionList>(`/api/vehicles/${encodeURIComponent(id)}/actions?limit=${limit}`),

  /** Reminders are scoped to the authenticated user by the server. */
  listReminders: (filters: ReminderFilters = {}, limit = 100, offset = 0) => {
    const params = new URLSearchParams({ limit: String(limit), offset: String(offset) })
    for (const [key, value] of Object.entries(filters)) if (value) params.set(key, value)
    return request<ReminderList>(`/api/reminders?${params.toString()}`)
  },
  getReminder: (id: string) => request<Reminder>(`/api/reminders/${encodeURIComponent(id)}`),
  createReminder: (data: ReminderCreate) =>
    request<Reminder>('/api/reminders', { method: 'POST', body: JSON.stringify(data) }),
  updateReminder: (id: string, data: ReminderUpdate) =>
    request<Reminder>(`/api/reminders/${encodeURIComponent(id)}`, { method: 'PATCH', body: JSON.stringify(data) }),
  completeReminder: (id: string) =>
    request<Reminder>(`/api/reminders/${encodeURIComponent(id)}/complete`, { method: 'POST' }),
  deleteReminder: (id: string) =>
    request<void>(`/api/reminders/${encodeURIComponent(id)}?confirm=true`, { method: 'DELETE' }),

  /**
   * Ask the Local AI Brain (Ollama on this machine, via the backend). It only answers:
   * nothing is executed. The response shape is checked; anything unexpected is an error.
   */
  assistantCommand: async (command: string, signal?: AbortSignal): Promise<AssistantCommandResponse> => {
    const body = await request<unknown>(
      '/api/assistant/command',
      { method: 'POST', body: JSON.stringify({ command }), signal },
      ASSISTANT_TIMEOUT_MS,
    )
    const parsed = parseAssistantResponse(body)
    if (!parsed) throw new ApiError('Phản hồi không hợp lệ từ máy chủ AURA', 200, null, INVALID_RESPONSE_CODE)
    return parsed
  },
}
