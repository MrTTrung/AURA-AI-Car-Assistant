import { act } from '@testing-library/react'

/**
 * Controllable stand-in for the browser's speechSynthesis (jsdom has none).
 * It only checks how AURA drives the API; it proves nothing about real audio.
 */
export class FakeUtterance {
  voice: SpeechSynthesisVoice | null = null
  lang = ''
  rate = 1
  pitch = 1
  onstart: ((ev: Event) => void) | null = null
  onend: ((ev: Event) => void) | null = null
  onerror: ((ev: { error: string }) => void) | null = null
  text: string
  constructor(text: string) {
    this.text = text
  }
}

export class FakeSynth extends EventTarget {
  spoken: FakeUtterance[] = []
  current: FakeUtterance | null = null
  cancelCount = 0
  failOnSpeak = false

  voices: SpeechSynthesisVoice[]
  constructor(voices: SpeechSynthesisVoice[]) {
    super()
    this.voices = voices
  }

  getVoices() {
    return this.voices
  }
  speak(u: FakeUtterance) {
    if (this.failOnSpeak) throw new Error('speech engine unavailable')
    this.spoken.push(u)
    this.current = u
  }
  /** Like Chrome: cancelling fires `interrupted` on the utterance being spoken. */
  cancel() {
    this.cancelCount++
    const u = this.current
    this.current = null
    u?.onerror?.({ error: 'interrupted' })
  }

  // ---- browser events, wrapped in act for React ----
  emitStart() {
    const u = this.current
    act(() => u?.onstart?.(new Event('start')))
  }
  emitEnd(u: FakeUtterance | null = this.current) {
    if (u === this.current) this.current = null
    act(() => u?.onend?.(new Event('end')))
  }
  emitError(error: string) {
    const u = this.current
    this.current = null
    act(() => u?.onerror?.({ error }))
  }
  /** The browser finished (re)loading its voice list. */
  setVoices(voices: SpeechSynthesisVoice[]) {
    this.voices = voices
    act(() => {
      this.dispatchEvent(new Event('voiceschanged'))
    })
  }
}

export function voice(name: string, lang: string, localService: boolean, isDefault = false) {
  return { name, lang, localService, default: isDefault, voiceURI: name } as SpeechSynthesisVoice
}

/** Voices like those on a Windows PC with Edge: local English, online Vietnamese. */
export const EN_LOCAL = voice('Microsoft David - English (United States)', 'en-US', true, true)
export const VI_ONLINE = voice('Microsoft HoaiMy Online (Natural) - Vietnamese (Vietnam)', 'vi-VN', false)
export const VI_LOCAL = voice('Microsoft An - Vietnamese (Vietnam)', 'vi-VN', true)

export function fakeSynthesisWindow(voices: SpeechSynthesisVoice[]) {
  const synth = new FakeSynth(voices)
  return { win: { speechSynthesis: synth, SpeechSynthesisUtterance: FakeUtterance }, synth }
}
