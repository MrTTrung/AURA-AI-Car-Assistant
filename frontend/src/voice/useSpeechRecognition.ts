import { useCallback, useEffect, useRef, useState } from 'react'
import { normalizeCommand } from '../utils/assistantReply'
import {
  getRecognitionConstructor,
  recognitionUnsupportedReason,
  startRecognition,
  type RecognitionErrorKind,
  type RecognitionSession,
  type UnsupportedReason,
} from './recognition'

/**
 * - `starting`: start() was called; the browser may be asking for microphone permission.
 * - `listening`: the browser reported that audio capture started.
 * - `processing`: speech ended or the user pressed stop; waiting for the final result.
 * Every transition follows a browser event or a user action: no timers.
 */
export type RecognitionStatus = 'idle' | 'starting' | 'listening' | 'processing' | 'error' | 'interrupted'

interface Options {
  /** Called once per session with the recognised, non-empty text. Never sends anything. */
  onTranscript: (text: string) => void
  /** Test seam: the window to read the Web Speech API from. */
  win?: object
}

export function useSpeechRecognition({ onTranscript, win }: Options) {
  const target = win ?? window
  const [unsupported] = useState<UnsupportedReason | null>(() => recognitionUnsupportedReason(target))
  const [status, setStatus] = useState<RecognitionStatus>('idle')
  const [interim, setInterim] = useState('')
  const [error, setError] = useState<RecognitionErrorKind | null>(null)

  const session = useRef<RecognitionSession | null>(null)
  const cancelled = useRef(false)
  const failure = useRef<RecognitionErrorKind | null>(null)
  const mounted = useRef(true)
  const transcriptHandler = useRef(onTranscript)
  useEffect(() => {
    transcriptHandler.current = onTranscript
  }, [onTranscript])

  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
      session.current?.abort() // leaving the page always releases the microphone
      session.current = null
    }
  }, [])

  const start = useCallback(() => {
    const Ctor = getRecognitionConstructor(target)
    if (!Ctor || session.current) return
    cancelled.current = false
    failure.current = null
    setError(null)
    setInterim('')
    setStatus('starting')
    try {
      session.current = startRecognition(Ctor, {
        onListening: () => mounted.current && setStatus('listening'),
        onSpeechEnd: () => mounted.current && setStatus((s) => (s === 'listening' ? 'processing' : s)),
        onInterim: (text) => mounted.current && setInterim(text),
        onError: (kind) => {
          failure.current = kind
          if (!mounted.current || kind === 'aborted') return
          setError(kind)
          setStatus('error')
        },
        onEnd: ({ finalText, interimText }) => {
          session.current = null
          if (!mounted.current) return
          setInterim('')
          if (cancelled.current || failure.current === 'aborted') {
            // Cancelled by the user: discard silently. Aborted by the browser: explain.
            setError(cancelled.current ? null : 'aborted')
            setStatus('interrupted')
            return
          }
          if (failure.current) return // error already shown
          const text = normalizeCommand(finalText || interimText)
          if (!text) {
            setError('empty')
            setStatus('error')
            return
          }
          setStatus('idle')
          transcriptHandler.current(text)
        },
      })
    } catch {
      session.current = null
      setError('start-failed')
      setStatus('error')
    }
  }, [target])

  /** Stop listening; whatever was recognised is still delivered. */
  const stop = useCallback(() => {
    if (!session.current) return
    setStatus('processing')
    session.current.stop()
  }, [])

  /** Cancel listening; the result is discarded. */
  const cancel = useCallback(() => {
    if (!session.current) return
    cancelled.current = true
    session.current.abort()
  }, [])

  /** Clear an error/interrupted state (no effect while a session is running). */
  const reset = useCallback(() => {
    if (session.current) return
    setError(null)
    setStatus('idle')
  }, [])

  return { unsupported, status, interim, error, start, stop, cancel, reset }
}
