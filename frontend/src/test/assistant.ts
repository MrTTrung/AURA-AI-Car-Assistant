import { vi } from 'vitest'
import type { AssistantCommandResponse } from '../types/assistant'
import { jsonResponse } from './fixtures'

/** A response shaped exactly like the backend `AssistantCommandResponse`. */
export function assistantResponse(overrides: Partial<AssistantCommandResponse> = {}): AssistantCommandResponse {
  return {
    kind: 'ANSWER',
    reply: 'Đây là câu trả lời của AI cục bộ.',
    language: 'vi',
    intent: 'GENERAL_QUESTION',
    params: {},
    missing: [],
    control_category: null,
    executed: false,
    ...overrides,
  }
}

/** Default test backend: answers every command with a reply quoting it. */
export const echoReply = (command: string) =>
  jsonResponse(assistantResponse({ reply: `AURA trả lời: “${command}”` }))

export function errorResponse(status: number, detail: string, code?: string, correlationId = 'corr-test-0001') {
  return new Response(JSON.stringify({ detail, ...(code ? { code } : {}), correlation_id: correlationId }), {
    status,
    headers: { 'Content-Type': 'application/json', 'X-Correlation-ID': correlationId },
  })
}

type Handler = (command: string, init: RequestInit | undefined) => Response | Promise<Response>

/**
 * Replace `fetch` with a fake backend for `POST /api/assistant/command`; any other URL is a
 * test failure. Returns the mock so tests can count calls.
 */
export function stubAssistant(handler: Handler = echoReply) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    if (url !== '/api/assistant/command' || init?.method !== 'POST') {
      throw new Error(`unexpected request: ${init?.method ?? 'GET'} ${url}`)
    }
    const { command } = JSON.parse(String(init.body)) as { command: string }
    return handler(command, init)
  })
  vi.stubGlobal('fetch', fn)
  return fn
}

/** A promise the test resolves by hand (to keep a request in flight). */
export function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (reason: unknown) => void
  const promise = new Promise<T>((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

/** Like a real fetch: rejects with AbortError when the request's signal is aborted. */
export function abortable(init: RequestInit | undefined, pending: Promise<Response>): Promise<Response> {
  return new Promise<Response>((resolve, reject) => {
    const signal = init?.signal
    const onAbort = () => reject(new DOMException('The operation was aborted.', 'AbortError'))
    if (signal?.aborted) return onAbort()
    signal?.addEventListener('abort', onAbort)
    pending.then(resolve, reject)
  })
}
