import { describe, expect, it, vi } from 'vitest'
import { EN_LOCAL, FakeUtterance, VI_LOCAL, VI_ONLINE, fakeSynthesisWindow, voice } from '../test/fakeSynthesis'
import {
  getSynthesisEnv,
  isVietnamese,
  mapSynthesisError,
  pickLocalVietnameseVoice,
  speak,
  synthesisErrorMessage,
  type SpeakHandlers,
  type SynthesisEnv,
} from './synthesis'

const handlers = (): SpeakHandlers => ({ onStart: vi.fn(), onEnd: vi.fn(), onError: vi.fn() })
const envOf = (win: object) => getSynthesisEnv(win) as SynthesisEnv

describe('support detection', () => {
  it('is unsupported without speechSynthesis (jsdom)', () => {
    expect(getSynthesisEnv(window)).toBeNull()
    expect(getSynthesisEnv({})).toBeNull()
    expect(getSynthesisEnv({ speechSynthesis: {} })).toBeNull() // no utterance constructor
  })

  it('is supported with speechSynthesis and SpeechSynthesisUtterance', () => {
    expect(getSynthesisEnv(fakeSynthesisWindow([]).win)).not.toBeNull()
  })
})

describe('voice selection', () => {
  it.each([
    ['vi-VN', true],
    ['vi', true],
    ['vi_VN', true],
    ['VI-vn', true],
    ['en-US', false],
    ['vie', false],
    ['', false],
  ])('isVietnamese(%s) = %s', (lang, expected) => {
    expect(isVietnamese({ lang })).toBe(expected)
  })

  it('finds nothing without Vietnamese voices', () => {
    expect(pickLocalVietnameseVoice([])).toBeNull()
    expect(pickLocalVietnameseVoice([EN_LOCAL])).toBeNull()
  })

  it('never picks a cloud Vietnamese voice, even as the default', () => {
    expect(pickLocalVietnameseVoice([EN_LOCAL, VI_ONLINE])).toBeNull()
    expect(pickLocalVietnameseVoice([voice('Cloud vi', 'vi-VN', false, true)])).toBeNull()
  })

  it('requires localService to be exactly true', () => {
    const odd = { name: 'x', lang: 'vi-VN', default: false, voiceURI: 'x' } as SpeechSynthesisVoice
    expect(pickLocalVietnameseVoice([odd])).toBeNull()
  })

  it('picks the local Vietnamese voice among others', () => {
    expect(pickLocalVietnameseVoice([EN_LOCAL, VI_ONLINE, VI_LOCAL])).toBe(VI_LOCAL)
  })

  it('prefers vi-VN, then the default voice', () => {
    const viOnly = voice('Generic vi', 'vi', true)
    const viDefault = voice('Default vi-VN', 'vi-VN', true, true)
    expect(pickLocalVietnameseVoice([viOnly, VI_LOCAL])).toBe(VI_LOCAL)
    expect(pickLocalVietnameseVoice([VI_LOCAL, viDefault])).toBe(viDefault)
  })
})

describe('speak', () => {
  it('speaks the text with the given local voice', () => {
    const { win, synth } = fakeSynthesisWindow([VI_LOCAL])
    speak(envOf(win), VI_LOCAL, 'Xin chào', handlers())
    expect(synth.spoken).toHaveLength(1)
    const u = synth.spoken[0]
    expect(u).toBeInstanceOf(FakeUtterance)
    expect(u.text).toBe('Xin chào')
    expect(u.voice).toBe(VI_LOCAL)
    expect(u.lang).toBe('vi-VN')
  })

  it('cancels anything already speaking before speaking (no overlap)', () => {
    const { win, synth } = fakeSynthesisWindow([VI_LOCAL])
    const first = handlers()
    speak(envOf(win), VI_LOCAL, 'Một', first)
    const cancelsBefore = synth.cancelCount
    speak(envOf(win), VI_LOCAL, 'Hai', handlers())
    expect(synth.cancelCount).toBe(cancelsBefore + 1)
    expect(synth.current?.text).toBe('Hai')
    // The first answer was interrupted by the browser: reported as ended, not as an error.
    expect(first.onEnd).toHaveBeenCalledOnce()
    expect(first.onError).not.toHaveBeenCalled()
  })

  it('reports start, end and errors', () => {
    const { win, synth } = fakeSynthesisWindow([VI_LOCAL])
    const h = handlers()
    speak(envOf(win), VI_LOCAL, 'Một', h)
    synth.emitStart()
    expect(h.onStart).toHaveBeenCalledOnce()
    synth.emitEnd()
    expect(h.onEnd).toHaveBeenCalledOnce()

    const h2 = handlers()
    speak(envOf(win), VI_LOCAL, 'Hai', h2)
    synth.emitError('audio-hardware')
    expect(h2.onError).toHaveBeenCalledWith('audio-hardware')
  })

  it('ignores events after its own cancel', () => {
    const { win, synth } = fakeSynthesisWindow([VI_LOCAL])
    const h = handlers()
    const session = speak(envOf(win), VI_LOCAL, 'Một', h)
    const u = synth.current
    session.cancel()
    synth.emitEnd(u)
    expect(h.onEnd).not.toHaveBeenCalled()
    expect(h.onError).not.toHaveBeenCalled()
  })

  it.each([
    ['audio-busy', 'audio-busy'],
    ['audio-hardware', 'audio-hardware'],
    ['not-allowed', 'not-allowed'],
    ['voice-unavailable', 'voice-unavailable'],
    ['language-unavailable', 'voice-unavailable'],
    ['text-too-long', 'text-too-long'],
    ['synthesis-failed', 'synthesis-failed'],
    ['network', 'synthesis-failed'],
    ['whatever', 'synthesis-failed'],
  ] as const)('maps %s -> %s', (code, kind) => {
    expect(mapSynthesisError(code)).toBe(kind)
    expect(synthesisErrorMessage(kind)).toBeTruthy()
  })
})
