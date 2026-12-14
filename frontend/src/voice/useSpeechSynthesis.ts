import { useCallback, useEffect, useRef, useState } from 'react'
import {
  getSynthesisEnv,
  pickLocalVietnameseVoice,
  speak as speakWith,
  type SpeakSession,
  type SynthesisErrorKind,
} from './synthesis'

/**
 * - `loading`: the browser has not listed its voices yet (Chrome fills the list later
 *   and fires `voiceschanged`).
 * - `speaking`: the engine reported `start` for the current answer.
 * Every transition follows a browser event or a user action: no timers.
 */
export type SynthesisStatus =
  | 'idle'
  | 'loading'
  | 'speaking'
  | 'error'
  | 'unsupported'
  | 'no-local-vietnamese-voice'

interface VoiceState {
  status: 'loading' | 'ready' | 'no-local-vietnamese-voice'
  voice: SpeechSynthesisVoice | null
}

function readVoices(synth: SpeechSynthesis): VoiceState {
  const voices = synth.getVoices()
  if (voices.length === 0) return { status: 'loading', voice: null }
  const voice = pickLocalVietnameseVoice(voices)
  return voice ? { status: 'ready', voice } : { status: 'no-local-vietnamese-voice', voice: null }
}

interface Options {
  /** Test seam: the window to read `speechSynthesis` from. */
  win?: object
}

export function useSpeechSynthesis({ win }: Options = {}) {
  const [env] = useState(() => getSynthesisEnv(win ?? window))
  const [voices, setVoices] = useState<VoiceState>(() =>
    env ? readVoices(env.speechSynthesis) : { status: 'loading', voice: null },
  )
  /** Message currently queued or being spoken. */
  const [activeId, setActiveId] = useState<number | null>(null)
  const [started, setStarted] = useState(false)
  const [error, setError] = useState<SynthesisErrorKind | null>(null)

  const session = useRef<SpeakSession | null>(null)
  const mounted = useRef(true)

  const reloadVoices = useCallback(() => {
    if (env) setVoices(readVoices(env.speechSynthesis))
  }, [env])

  useEffect(() => {
    mounted.current = true
    if (!env) return
    const synth = env.speechSynthesis
    const onChange = () => {
      if (mounted.current) setVoices(readVoices(synth))
    }
    synth.addEventListener?.('voiceschanged', onChange)
    return () => {
      mounted.current = false
      synth.removeEventListener?.('voiceschanged', onChange)
      session.current?.cancel() // leaving the page always stops speaking
      session.current = null
    }
  }, [env])

  const stop = useCallback(() => {
    session.current?.cancel()
    session.current = null
    setActiveId(null)
    setStarted(false)
    setError(null)
  }, [])

  const speak = useCallback(
    (id: number, text: string) => {
      const voice = voices.voice
      if (!env || !voice) return
      session.current?.cancel()
      setError(null)
      setStarted(false)
      setActiveId(id)
      let current: SpeakSession | null = null
      const isCurrent = () => mounted.current && session.current === current
      try {
        current = speakWith(env, voice, text, {
          onStart: () => isCurrent() && setStarted(true),
          onEnd: () => {
            if (!isCurrent()) return
            session.current = null
            setActiveId(null)
            setStarted(false)
          },
          onError: (kind) => {
            if (!isCurrent()) return
            session.current = null
            setActiveId(null)
            setStarted(false)
            setError(kind)
          },
        })
        session.current = current
      } catch {
        session.current = null
        setActiveId(null)
        setError('start-failed')
      }
    },
    [env, voices.voice],
  )

  let status: SynthesisStatus
  if (!env) status = 'unsupported'
  else if (activeId !== null && started) status = 'speaking'
  else if (error) status = 'error'
  else if (voices.status === 'ready') status = 'idle'
  else status = voices.status

  return { status, voice: voices.voice, activeId, error, speak, stop, reloadVoices }
}
