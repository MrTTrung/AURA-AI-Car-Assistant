/**
 * Thin wrapper around the browser Web Speech API (`SpeechRecognition` /
 * `webkitSpeechRecognition`), independent of React. Approved in Task 10 (decision 1):
 * push-to-talk only, no background listening, no wake word. Audio never passes
 * through this code: the browser captures and recognises it. Nothing is recorded
 * or stored here.
 *
 * TypeScript's DOM library has no SpeechRecognition types, so the minimal subset
 * used here is declared below.
 */

export interface SpeechAlternativeLike {
  readonly transcript: string
  readonly confidence: number
}

export interface SpeechResultLike {
  readonly isFinal: boolean
  readonly length: number
  readonly [index: number]: SpeechAlternativeLike
}

export interface SpeechResultListLike {
  readonly length: number
  readonly [index: number]: SpeechResultLike
}

export interface SpeechRecognitionEventLike {
  readonly resultIndex: number
  readonly results: SpeechResultListLike
}

export interface SpeechRecognitionErrorEventLike {
  readonly error: string
  readonly message?: string
}

export interface SpeechRecognitionLike {
  lang: string
  continuous: boolean
  interimResults: boolean
  maxAlternatives: number
  onstart: ((ev: Event) => void) | null
  onspeechend: ((ev: Event) => void) | null
  onresult: ((ev: SpeechRecognitionEventLike) => void) | null
  onerror: ((ev: SpeechRecognitionErrorEventLike) => void) | null
  onend: ((ev: Event) => void) | null
  start(): void
  stop(): void
  abort(): void
}

export type SpeechRecognitionConstructor = new () => SpeechRecognitionLike

export const RECOGNITION_LANG = 'vi-VN'

type SpeechWindow = {
  SpeechRecognition?: SpeechRecognitionConstructor
  webkitSpeechRecognition?: SpeechRecognitionConstructor
  isSecureContext?: boolean
}

export type UnsupportedReason = 'no-api' | 'insecure-context'

/** Why speech recognition cannot be used here, or null when it can. */
export function recognitionUnsupportedReason(win: object = window): UnsupportedReason | null {
  const w = win as SpeechWindow
  if (!w.SpeechRecognition && !w.webkitSpeechRecognition) return 'no-api'
  // Browsers only give the microphone to secure contexts (https, localhost).
  if (w.isSecureContext === false) return 'insecure-context'
  return null
}

export function getRecognitionConstructor(win: object = window): SpeechRecognitionConstructor | null {
  if (recognitionUnsupportedReason(win)) return null
  const w = win as SpeechWindow
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null
}

export type RecognitionErrorKind =
  | 'permission-denied'
  | 'service-not-allowed'
  | 'no-speech'
  | 'audio-capture'
  | 'network'
  | 'aborted'
  | 'language-not-supported'
  | 'empty'
  | 'start-failed'
  | 'unknown'

/** Map a `SpeechRecognitionErrorEvent.error` code to the kinds the UI explains. */
export function mapRecognitionError(code: string): RecognitionErrorKind {
  switch (code) {
    case 'not-allowed':
      return 'permission-denied'
    case 'service-not-allowed':
      return 'service-not-allowed'
    case 'no-speech':
      return 'no-speech'
    case 'audio-capture':
      return 'audio-capture'
    case 'network':
      return 'network'
    case 'aborted':
      return 'aborted'
    case 'language-not-supported':
      return 'language-not-supported'
    default:
      return 'unknown'
  }
}

const ERROR_MESSAGES: Record<RecognitionErrorKind, string> = {
  'permission-denied':
    'Quyền microphone bị từ chối. Hãy cho phép microphone trong cài đặt trang của trình duyệt, hoặc nhập văn bản.',
  'service-not-allowed':
    'Trình duyệt không cho phép dùng dịch vụ nhận dạng giọng nói. Hãy nhập văn bản.',
  'no-speech': 'Không nghe thấy giọng nói. Hãy thử lại và nói gần microphone hơn.',
  'audio-capture': 'Không tìm thấy microphone, hoặc microphone đang được ứng dụng khác sử dụng.',
  network: 'Không kết nối được dịch vụ nhận dạng giọng nói. Kiểm tra Internet rồi thử lại, hoặc nhập văn bản.',
  aborted: 'Nhận dạng giọng nói đã bị dừng giữa chừng.',
  'language-not-supported': 'Trình duyệt này không hỗ trợ nhận dạng tiếng Việt. Hãy nhập văn bản.',
  empty: 'Không nhận dạng được nội dung nào. Hãy thử lại hoặc nhập văn bản.',
  'start-failed': 'Không bật được nhận dạng giọng nói. Hãy thử lại.',
  unknown: 'Nhận dạng giọng nói gặp lỗi. Hãy thử lại hoặc nhập văn bản.',
}

export function recognitionErrorMessage(kind: RecognitionErrorKind): string {
  return ERROR_MESSAGES[kind]
}

export const UNSUPPORTED_MESSAGES: Record<UnsupportedReason, string> = {
  'no-api': 'Trình duyệt này không hỗ trợ nhận dạng giọng nói. Hãy nhập câu lệnh vào ô văn bản.',
  'insecure-context':
    'Microphone chỉ dùng được trên trang an toàn (https hoặc localhost). Hãy nhập câu lệnh vào ô văn bản.',
}

export interface RecognitionHandlers {
  /** The browser started capturing audio (`start` event). */
  onListening: () => void
  /** The user stopped speaking; the browser is finishing recognition (`speechend`). */
  onSpeechEnd: () => void
  /** Not-yet-final text, for live display only. */
  onInterim: (text: string) => void
  onError: (kind: RecognitionErrorKind) => void
  /** Always the last callback of a session (`end` event). */
  onEnd: (result: { finalText: string; interimText: string }) => void
}

export interface RecognitionSession {
  /** Stop listening and keep what was recognised. */
  stop: () => void
  /** Cancel: stop immediately and discard the result. */
  abort: () => void
}

/**
 * Start one recognition session (single utterance, interim results on).
 * Throws if the browser refuses to start (e.g. already started).
 */
export function startRecognition(
  Ctor: SpeechRecognitionConstructor,
  handlers: RecognitionHandlers,
  lang: string = RECOGNITION_LANG,
): RecognitionSession {
  const rec = new Ctor()
  rec.lang = lang
  rec.continuous = false
  rec.interimResults = true
  rec.maxAlternatives = 1

  let finalText = ''
  let interimText = ''

  rec.onstart = () => handlers.onListening()
  rec.onspeechend = () => handlers.onSpeechEnd()
  rec.onresult = (event) => {
    let final = ''
    let interim = ''
    for (let i = 0; i < event.results.length; i++) {
      const result = event.results[i]
      const text = result.length > 0 ? result[0].transcript : ''
      if (result.isFinal) final += text
      else interim += text
    }
    finalText = final
    interimText = interim
    handlers.onInterim(`${final}${interim}`)
  }
  rec.onerror = (event) => handlers.onError(mapRecognitionError(event.error))
  rec.onend = () => {
    rec.onstart = rec.onspeechend = rec.onresult = rec.onerror = rec.onend = null
    handlers.onEnd({ finalText, interimText })
  }

  rec.start()
  return { stop: () => rec.stop(), abort: () => rec.abort() }
}
