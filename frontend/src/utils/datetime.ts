// The app's display timezone (CLAUDE.md: default Asia/Ho_Chi_Minh). Vietnam has no DST,
// so the offset is always +07:00.
export const APP_TIMEZONE = 'Asia/Ho_Chi_Minh'
const OFFSET = '+07:00'
const OFFSET_MS = 7 * 60 * 60 * 1000

/** `YYYY-MM-DDTHH:mm` (from <input type="datetime-local">) in Vietnam time → ISO 8601 with offset. */
export function vnLocalToIso(local: string): string | null {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(local)) return null
  const iso = `${local}:00${OFFSET}`
  return Number.isNaN(new Date(iso).getTime()) ? null : iso
}

/** Absolute instant → `YYYY-MM-DDTHH:mm` in Vietnam time (value for datetime-local). */
export function isoToVnLocal(iso: string): string {
  const d = new Date(new Date(iso).getTime() + OFFSET_MS)
  return d.toISOString().slice(0, 16)
}

/** e.g. "08:00 15/12/2026" in Asia/Ho_Chi_Minh. */
export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return '—'
  const time = d.toLocaleTimeString('vi-VN', { timeZone: APP_TIMEZONE, hour: '2-digit', minute: '2-digit', hour12: false })
  const date = d.toLocaleDateString('vi-VN', { timeZone: APP_TIMEZONE, day: '2-digit', month: '2-digit', year: 'numeric' })
  return `${time} ${date}`
}

/** Calendar day `YYYY-MM-DD` of an instant in Vietnam time (for "today" comparisons). */
export function vnDateKey(value: string | number | Date): string {
  return new Date(value).toLocaleDateString('en-CA', { timeZone: APP_TIMEZONE })
}
