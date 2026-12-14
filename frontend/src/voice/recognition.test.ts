import { describe, expect, it, vi } from 'vitest'
import { FakeRecognition, fakeSpeechWindow, lastRecognition } from '../test/fakeSpeech'
import {
  getRecognitionConstructor,
  mapRecognitionError,
  recognitionErrorMessage,
  recognitionUnsupportedReason,
  startRecognition,
  type RecognitionHandlers,
} from './recognition'

const handlers = (): RecognitionHandlers => ({
  onListening: vi.fn(),
  onSpeechEnd: vi.fn(),
  onInterim: vi.fn(),
  onError: vi.fn(),
  onEnd: vi.fn(),
})

describe('support detection', () => {
  it('reports no API when the browser has none (jsdom, Firefox)', () => {
    expect(recognitionUnsupportedReason({})).toBe('no-api')
    expect(recognitionUnsupportedReason(window)).toBe('no-api')
    expect(getRecognitionConstructor({})).toBeNull()
  })

  it('accepts the standard and the webkit-prefixed constructor', () => {
    expect(getRecognitionConstructor(fakeSpeechWindow())).toBe(FakeRecognition)
    expect(getRecognitionConstructor(fakeSpeechWindow(true))).toBe(FakeRecognition)
  })

  it('refuses insecure contexts (no microphone outside https/localhost)', () => {
    const win = { ...fakeSpeechWindow(), isSecureContext: false }
    expect(recognitionUnsupportedReason(win)).toBe('insecure-context')
    expect(getRecognitionConstructor(win)).toBeNull()
  })
})

describe('error mapping', () => {
  it.each([
    ['not-allowed', 'permission-denied'],
    ['service-not-allowed', 'service-not-allowed'],
    ['no-speech', 'no-speech'],
    ['audio-capture', 'audio-capture'],
    ['network', 'network'],
    ['aborted', 'aborted'],
    ['language-not-supported', 'language-not-supported'],
    ['bad-grammar', 'unknown'],
    ['something-new', 'unknown'],
  ] as const)('%s -> %s', (code, kind) => {
    expect(mapRecognitionError(code)).toBe(kind)
    expect(recognitionErrorMessage(kind)).toBeTruthy()
  })

  it('never names a speech provider', () => {
    for (const kind of ['network', 'service-not-allowed', 'unknown'] as const)
      expect(recognitionErrorMessage(kind)).not.toMatch(/google|microsoft|apple/i)
  })
})

describe('startRecognition', () => {
  it('configures one Vietnamese utterance with interim results and starts it', () => {
    fakeSpeechWindow()
    startRecognition(FakeRecognition, handlers())
    const rec = lastRecognition()
    expect(rec.lang).toBe('vi-VN')
    expect(rec.continuous).toBe(false)
    expect(rec.interimResults).toBe(true)
    expect(rec.maxAlternatives).toBe(1)
    expect(rec.started).toBe(true)
  })

  it('reports events, interim text and the final result at the end', () => {
    fakeSpeechWindow()
    const h = handlers()
    startRecognition(FakeRecognition, h)
    const rec = lastRecognition()
    rec.emitStart()
    expect(h.onListening).toHaveBeenCalledOnce()
    rec.emitResult([['bật điều', false]])
    expect(h.onInterim).toHaveBeenLastCalledWith('bật điều')
    rec.emitResult([
      ['bật điều hòa', true],
      [' hai hai độ', false],
    ])
    expect(h.onInterim).toHaveBeenLastCalledWith('bật điều hòa hai hai độ')
    rec.emitSpeechEnd()
    expect(h.onSpeechEnd).toHaveBeenCalledOnce()
    rec.emitEnd()
    expect(h.onEnd).toHaveBeenCalledWith({ finalText: 'bật điều hòa', interimText: ' hai hai độ' })
    // Handlers are detached after the end: late events are ignored.
    expect(rec.onresult).toBeNull()
    expect(rec.onend).toBeNull()
  })

  it('maps errors', () => {
    fakeSpeechWindow()
    const h = handlers()
    startRecognition(FakeRecognition, h)
    lastRecognition().emitError('not-allowed')
    expect(h.onError).toHaveBeenCalledWith('permission-denied')
  })

  it('stop() and abort() reach the browser object', () => {
    fakeSpeechWindow()
    const session = startRecognition(FakeRecognition, handlers())
    session.stop()
    expect(lastRecognition().stopped).toBe(true)
    session.abort()
    expect(lastRecognition().aborted).toBe(true)
  })
})
