import { afterEach, describe, expect, it, vi } from 'vitest'
import { abortable, assistantResponse, deferred, errorResponse, stubAssistant } from '../test/assistant'
import { jsonResponse } from '../test/fixtures'
import { ASSISTANT_TIMEOUT_MS, ApiError, CLIENT_ERROR_CODES, INVALID_RESPONSE_CODE, api } from './api'

afterEach(() => {
  vi.useRealTimers()
})

async function failure(promise: Promise<unknown>): Promise<ApiError> {
  try {
    await promise
  } catch (e) {
    expect(e).toBeInstanceOf(ApiError)
    return e as ApiError
  }
  throw new Error('expected the request to fail')
}

describe('api.assistantCommand', () => {
  it('POSTs { command } as JSON to the local endpoint and returns the checked body', async () => {
    const body = assistantResponse({ kind: 'CLARIFY', intent: 'GET_ROUTE', missing: ['destination'] })
    const fetchSpy = stubAssistant(() => jsonResponse(body))
    await expect(api.assistantCommand('Chỉ đường')).resolves.toEqual(body)
    const [url, init] = fetchSpy.mock.calls[0]
    expect(url).toBe('/api/assistant/command')
    expect(init?.method).toBe('POST')
    expect(init?.body).toBe(JSON.stringify({ command: 'Chỉ đường' }))
    expect(new Headers(init?.headers).get('Content-Type')).toBe('application/json')
    expect(new Headers(init?.headers).get('Authorization')).toBeNull()
  })

  it('keeps the backend error code, status and correlation ID', async () => {
    stubAssistant(() => errorResponse(503, 'The local AI is not available.', 'local_llm_unavailable', 'id-12345678'))
    const e = await failure(api.assistantCommand('x'))
    expect(e.status).toBe(503)
    expect(e.code).toBe('local_llm_unavailable')
    expect(e.correlationId).toBe('id-12345678')
  })

  it('ignores an error code that does not look like one', async () => {
    stubAssistant(() => errorResponse(500, 'x', 'Bad Code <script>'))
    expect((await failure(api.assistantCommand('x'))).code).toBeNull()
  })

  it('a 200 body outside the contract is an error', async () => {
    stubAssistant(() => jsonResponse({ ...assistantResponse(), executed: true }))
    const e = await failure(api.assistantCommand('x'))
    expect(e.code).toBe(INVALID_RESPONSE_CODE)
  })

  it('the caller can cancel', async () => {
    const pending = deferred<Response>()
    stubAssistant((_c, init) => abortable(init, pending.promise))
    const controller = new AbortController()
    const call = api.assistantCommand('x', controller.signal)
    controller.abort()
    const e = await failure(call)
    expect(e.code).toBe(CLIENT_ERROR_CODES.aborted)
    expect(e.status).toBeNull()
  })

  it('waits longer than two local model calls, then times out', async () => {
    vi.useFakeTimers()
    expect(ASSISTANT_TIMEOUT_MS).toBeGreaterThan(2 * 60_000)
    let signal: AbortSignal | null | undefined
    stubAssistant((_c, init) => {
      signal = init?.signal
      return abortable(init, new Promise<Response>(() => {}))
    })
    const call = failure(api.assistantCommand('x'))
    await vi.advanceTimersByTimeAsync(ASSISTANT_TIMEOUT_MS - 1)
    expect(signal?.aborted).toBe(false)
    await vi.advanceTimersByTimeAsync(1)
    const e = await call
    expect(e.code).toBe(CLIENT_ERROR_CODES.timeout)
    expect(e.message).toBe('Hết thời gian chờ máy chủ')
  })

  it('a network failure is reported as such', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        throw new TypeError('Failed to fetch')
      }),
    )
    const e = await failure(api.assistantCommand('x'))
    expect(e.code).toBe(CLIENT_ERROR_CODES.network)
    expect(e.message).toBe('Không kết nối được máy chủ AURA')
  })
})

describe('shared request() is unchanged for other calls', () => {
  it('still times out after 4 s', async () => {
    vi.useFakeTimers()
    let signal: AbortSignal | null | undefined
    vi.stubGlobal(
      'fetch',
      vi.fn((_u: string, init?: RequestInit) => {
        signal = init?.signal
        return abortable(init, new Promise<Response>(() => {}))
      }),
    )
    const call = failure(api.health())
    await vi.advanceTimersByTimeAsync(4000)
    expect(signal?.aborted).toBe(true)
    expect((await call).code).toBe(CLIENT_ERROR_CODES.timeout)
  })
})
