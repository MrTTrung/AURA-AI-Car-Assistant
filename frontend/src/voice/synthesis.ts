/**
 * Local text-to-speech with the browser `speechSynthesis` (Task 10, module 3).
 *
 * Approved decision 2: only voices the browser reports as local
 * (`localService === true`) and Vietnamese are used. There is no fallback to a
 * network ("Online"/cloud) voice nor to another language: without a local
 * Vietnamese voice nothing is spoken. Nothing is recorded or stored; the text
 * never leaves this code except to the browser's local speech engine.
 */

/** The part of `window` used here (injectable for tests). */
export interface SynthesisEnv {
  speechSynthesis: SpeechSynthesis
  SpeechSynthesisUtterance: typeof SpeechSynthesisUtterance
}

/** The browser's speech synthesis API, or null when it has none. */
export function getSynthesisEnv(win: object = window): SynthesisEnv | null {
  const w = win as Partial<SynthesisEnv>
  if (!w.speechSynthesis || typeof w.SpeechSynthesisUtterance !== 'function') return null
  return { speechSynthesis: w.speechSynthesis, SpeechSynthesisUtterance: w.SpeechSynthesisUtterance }
}

/** BCP 47 tag is Vietnamese: `vi`, `vi-VN`, `vi_VN` (some engines use `_`). */
export function isVietnamese(voice: Pick<SpeechSynthesisVoice, 'lang'>): boolean {
  const lang = voice.lang.trim().toLowerCase().replace('_', '-')
  return lang === 'vi' || lang.startsWith('vi-')
}

/**
 * The local Vietnamese voice to use, or null. Never returns a voice whose
 * `localService` is not exactly `true`. Prefers `vi-VN`, then the system default.
 */
export function pickLocalVietnameseVoice(voices: readonly SpeechSynthesisVoice[]): SpeechSynthesisVoice | null {
  const candidates = voices.filter((v) => v.localService === true && isVietnamese(v))
  if (candidates.length === 0) return null
  const score = (v: SpeechSynthesisVoice) =>
    (v.lang.replace('_', '-').toLowerCase() === 'vi-vn' ? 2 : 0) + (v.default ? 1 : 0)
  return [...candidates].sort((a, b) => score(b) - score(a))[0]
}

export type SynthesisErrorKind =
  | 'audio-busy'
  | 'audio-hardware'
  | 'not-allowed'
  | 'voice-unavailable'
  | 'text-too-long'
  | 'synthesis-failed'
  | 'start-failed'

export function mapSynthesisError(code: string): SynthesisErrorKind {
  switch (code) {
    case 'audio-busy':
      return 'audio-busy'
    case 'audio-hardware':
      return 'audio-hardware'
    case 'not-allowed':
      return 'not-allowed'
    case 'voice-unavailable':
    case 'language-unavailable':
      return 'voice-unavailable'
    case 'text-too-long':
      return 'text-too-long'
    default:
      return 'synthesis-failed'
  }
}

const ERROR_MESSAGES: Record<SynthesisErrorKind, string> = {
  'audio-busy': 'Thiết bị âm thanh đang bận. Hãy thử đọc lại.',
  'audio-hardware': 'Không phát được âm thanh: kiểm tra loa hoặc tai nghe.',
  'not-allowed': 'Trình duyệt chưa cho phép phát giọng đọc. Hãy bấm "Đọc câu trả lời" lần nữa.',
  'voice-unavailable': 'Giọng đọc tiếng Việt cục bộ không còn khả dụng. Hãy tải lại danh sách giọng đọc.',
  'text-too-long': 'Câu trả lời quá dài để đọc.',
  'synthesis-failed': 'Không đọc được câu trả lời. Câu trả lời vẫn hiển thị bằng văn bản.',
  'start-failed': 'Không bắt đầu đọc được. Hãy thử lại.',
}

export function synthesisErrorMessage(kind: SynthesisErrorKind): string {
  return ERROR_MESSAGES[kind]
}

export interface SpeakHandlers {
  /** The engine started speaking (`start` event). */
  onStart: () => void
  /** Finished normally, or was cancelled by someone else (`end`, `interrupted`/`canceled`). */
  onEnd: () => void
  onError: (kind: SynthesisErrorKind) => void
}

export interface SpeakSession {
  /** Stop this utterance. Its later events are ignored. */
  cancel: () => void
}

/**
 * Speak `text` with `voice`. Anything already speaking or queued is cancelled first,
 * so two answers never overlap. Throws if the engine refuses the call.
 */
export function speak(
  env: SynthesisEnv,
  voice: SpeechSynthesisVoice,
  text: string,
  handlers: SpeakHandlers,
): SpeakSession {
  let live = true
  const utterance = new env.SpeechSynthesisUtterance(text)
  utterance.voice = voice
  utterance.lang = voice.lang
  utterance.rate = 1
  utterance.pitch = 1
  utterance.onstart = () => {
    if (live) handlers.onStart()
  }
  utterance.onend = () => {
    if (!live) return
    live = false
    handlers.onEnd()
  }
  utterance.onerror = (event) => {
    if (!live) return
    live = false
    // `interrupted` / `canceled`: stopped by a cancel() not made through this session.
    if (event.error === 'interrupted' || event.error === 'canceled') handlers.onEnd()
    else handlers.onError(mapSynthesisError(event.error))
  }

  env.speechSynthesis.cancel() // never overlap with a previous answer
  env.speechSynthesis.speak(utterance)
  return {
    cancel: () => {
      if (!live) return
      live = false
      env.speechSynthesis.cancel()
    },
  }
}
