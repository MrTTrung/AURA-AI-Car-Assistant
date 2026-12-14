import { describe, expect, it } from 'vitest'
import type { StatusField } from '../types/vehicle'
import { formatNumber, formatTime, reasonText, UNAVAILABLE_TEXT } from './format'

const field = (over: Partial<StatusField>): StatusField => ({
  value: 12.345,
  unit: '%',
  available: true,
  source: 'SIMULATOR',
  is_simulated: true,
  updated_at: '2026-12-14T08:00:00Z',
  reason: null,
  ...over,
})

describe('format utils', () => {
  it('formats available numbers with vi-VN locale', () => {
    expect(formatNumber(field({}), 1)).toBe('12,3')
    expect(formatNumber(field({ value: 12001.2 }), 1)).toBe('12.001,2')
  })

  it('returns a dash for unavailable or non-numeric fields', () => {
    expect(formatNumber(field({ available: false, value: null }))).toBe(UNAVAILABLE_TEXT)
    expect(formatNumber(field({ value: true }))).toBe(UNAVAILABLE_TEXT)
    expect(formatNumber(undefined)).toBe(UNAVAILABLE_TEXT)
  })

  it('explains why a value is unavailable', () => {
    expect(reasonText(field({ available: false, reason: 'NOT_SUPPORTED' }))).toBe('Xe không hỗ trợ')
    expect(reasonText(field({ available: false, reason: 'ADAPTER_ERROR' }))).toBe('Lỗi adapter')
  })

  it('formats time in Asia/Ho_Chi_Minh', () => {
    expect(formatTime('2026-12-14T08:00:00Z')).toBe('15:00:00')
    expect(formatTime(null)).toBe(UNAVAILABLE_TEXT)
    expect(formatTime('not a date')).toBe(UNAVAILABLE_TEXT)
  })
})
