import { useCallback, useEffect, useRef, useState } from 'react'

export interface PollingState<T> {
  data: T | null
  error: string | null
  loading: boolean
  /** Replace data immediately (e.g. with the response of a POST action). */
  setData: (value: T) => void
  refresh: () => Promise<void>
}

/**
 * Polls `fetcher` every `intervalMs`. Requests never overlap; on error the last
 * good data is DROPPED so the UI never shows stale values as if they were live.
 */
export function usePolling<T>(fetcher: () => Promise<T>, intervalMs: number): PollingState<T> {
  // `fetcher` must be a stable reference (e.g. a module-level api function).
  const [data, setDataState] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const inFlight = useRef(false)

  const refresh = useCallback(async () => {
    if (inFlight.current) return
    inFlight.current = true
    try {
      const result = await fetcher()
      setDataState(result)
      setError(null)
    } catch (err) {
      setDataState(null)
      setError(err instanceof Error ? err.message : 'Lỗi không xác định')
    } finally {
      inFlight.current = false
      setLoading(false)
    }
  }, [fetcher])

  useEffect(() => {
    // Polling an external system: state is only set after the awaited fetch resolves.
    // oxlint-disable-next-line react/set-state-in-effect
    void refresh()
    const id = setInterval(() => void refresh(), intervalMs)
    return () => clearInterval(id)
  }, [refresh, intervalMs])

  const setData = useCallback((value: T) => {
    setDataState(value)
    setError(null)
  }, [])

  return { data, error, loading, setData, refresh }
}
