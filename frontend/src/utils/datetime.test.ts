import { describe, expect, it } from 'vitest'
import { formatDateTime, isoToVnLocal, vnLocalToIso } from './datetime'

describe('datetime (Asia/Ho_Chi_Minh)', () => {
  it('turns a datetime-local value into ISO 8601 with the +07:00 offset', () => {
    expect(vnLocalToIso('2026-12-15T08:00')).toBe('2026-12-15T08:00:00+07:00')
    expect(new Date(vnLocalToIso('2026-12-15T08:00')!).toISOString()).toBe('2026-12-15T01:00:00.000Z')
  })

  it('rejects empty or malformed input instead of guessing', () => {
    expect(vnLocalToIso('')).toBeNull()
    expect(vnLocalToIso('2026-12-15')).toBeNull()
    expect(vnLocalToIso('2026-13-45T25:99')).toBeNull()
  })

  it('shows server UTC instants in Vietnam time', () => {
    expect(isoToVnLocal('2026-12-15T01:00:00Z')).toBe('2026-12-15T08:00')
    expect(isoToVnLocal('2026-12-14T20:30:00Z')).toBe('2026-12-15T03:30') // crosses midnight
    expect(formatDateTime('2026-12-15T01:00:00Z')).toBe('08:00 15/12/2026')
    expect(formatDateTime(null)).toBe('—')
  })
})
