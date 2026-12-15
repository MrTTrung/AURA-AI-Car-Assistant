import { describe, expect, it } from 'vitest'
import { ApiError, CLIENT_ERROR_CODES, INVALID_RESPONSE_CODE } from '../services/api'
import { ERROR_TEXT, describeAssistantError, isAbort } from './assistantErrors'

const err = (status: number | null, code: string | null = null, message = 'raw detail from server') =>
  new ApiError(message, status, 'corr-12345678', code)

describe('describeAssistantError', () => {
  it.each([
    ['401', err(401), ERROR_TEXT.unauthenticated, false, 'unauthenticated'],
    ['422 validation', err(422), ERROR_TEXT.invalid, false, null],
    ['503 local AI', err(503, 'local_llm_unavailable'), ERROR_TEXT.aiUnavailable, true, 'ai_unavailable'],
    ['503 other', err(503), ERROR_TEXT.serverUnavailable, true, 'server_unavailable'],
    ['504 local AI', err(504, 'local_llm_timeout'), ERROR_TEXT.aiTimeout, true, 'ai_unavailable'],
    ['504 other (proxy)', err(504), ERROR_TEXT.clientTimeout, true, 'server_unavailable'],
    ['500', err(500), ERROR_TEXT.serverError, true, 'server_unavailable'],
    ['502', err(502), ERROR_TEXT.serverError, true, 'server_unavailable'],
    ['network', err(null, CLIENT_ERROR_CODES.network), ERROR_TEXT.network, true, 'server_unavailable'],
    ['client timeout', err(null, CLIENT_ERROR_CODES.timeout), ERROR_TEXT.clientTimeout, true, 'server_unavailable'],
    ['bad 200 body', err(200, INVALID_RESPONSE_CODE), ERROR_TEXT.badResponse, true, 'server_unavailable'],
  ])('%s', (_name, error, message, retry, connection) => {
    const failure = describeAssistantError(error)
    expect(failure).toEqual({ message, retry, connection, correlationId: 'corr-12345678' })
    expect(failure.message).not.toContain('raw detail from server')
  })

  it('422 invalid_command: shows the guard message, unless it is suspiciously long', () => {
    expect(describeAssistantError(err(422, 'invalid_command', 'Câu lệnh trống.')).message).toBe('Câu lệnh trống.')
    expect(describeAssistantError(err(422, 'invalid_command', 'x'.repeat(301))).message).toBe(ERROR_TEXT.invalid)
  })

  it('anything that is not an ApiError is a generic server error', () => {
    expect(describeAssistantError(new Error('boom at C:\\x.py'))).toEqual({
      message: ERROR_TEXT.serverError,
      retry: true,
      connection: 'server_unavailable',
      correlationId: null,
    })
  })

  it('detects a cancelled request', () => {
    expect(isAbort(err(null, CLIENT_ERROR_CODES.aborted))).toBe(true)
    expect(isAbort(err(null, CLIENT_ERROR_CODES.timeout))).toBe(false)
    expect(isAbort(new Error('x'))).toBe(false)
  })
})
