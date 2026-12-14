import { act } from '@testing-library/react'
import type {
  SpeechRecognitionErrorEventLike,
  SpeechRecognitionEventLike,
  SpeechRecognitionLike,
} from '../voice/recognition'

/** Controllable stand-in for the browser's SpeechRecognition (jsdom has none). */
export class FakeRecognition implements SpeechRecognitionLike {
  static instances: FakeRecognition[] = []
  static failOnStart = false

  lang = ''
  continuous = true
  interimResults = false
  maxAlternatives = 0
  onstart: ((ev: Event) => void) | null = null
  onspeechend: ((ev: Event) => void) | null = null
  onresult: ((ev: SpeechRecognitionEventLike) => void) | null = null
  onerror: ((ev: SpeechRecognitionErrorEventLike) => void) | null = null
  onend: ((ev: Event) => void) | null = null
  started = false
  stopped = false
  aborted = false

  constructor() {
    FakeRecognition.instances.push(this)
  }

  start() {
    if (FakeRecognition.failOnStart) throw new DOMException('already started', 'InvalidStateError')
    this.started = true
  }
  stop() {
    this.stopped = true
  }
  abort() {
    this.aborted = true
  }

  // ---- events, as the browser would fire them (wrapped in act for React) ----
  emitStart() {
    act(() => this.onstart?.(new Event('start')))
  }
  emitSpeechEnd() {
    act(() => this.onspeechend?.(new Event('speechend')))
  }
  /** Each part is [transcript, isFinal]. */
  emitResult(parts: [string, boolean][]) {
    const results = parts.map(([transcript, isFinal]) => {
      const r: { isFinal: boolean; length: number; [i: number]: { transcript: string; confidence: number } } = {
        isFinal,
        length: 1,
      }
      r[0] = { transcript, confidence: 0.9 }
      return r
    })
    const list: { length: number; [i: number]: (typeof results)[number] } = { length: results.length }
    results.forEach((r, i) => (list[i] = r))
    act(() => this.onresult?.({ resultIndex: 0, results: list }))
  }
  emitError(error: string) {
    act(() => this.onerror?.({ error }))
  }
  emitEnd() {
    act(() => this.onend?.(new Event('end')))
  }
}

export function fakeSpeechWindow(prefixed = false): object {
  FakeRecognition.instances = []
  FakeRecognition.failOnStart = false
  return prefixed ? { webkitSpeechRecognition: FakeRecognition } : { SpeechRecognition: FakeRecognition }
}

export const lastRecognition = (): FakeRecognition => {
  const r = FakeRecognition.instances.at(-1)
  if (!r) throw new Error('no SpeechRecognition was created')
  return r
}
