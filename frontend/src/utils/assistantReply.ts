import {
  ASSISTANT_INTENTS,
  ASSISTANT_REPLY_KINDS,
  CONTROL_CATEGORIES,
  type AssistantCommandResponse,
  type AssistantIntent,
  type AssistantReplyInfo,
} from '../types/assistant'

export function normalizeCommand(text: string): string {
  return text.replace(/\s+/g, ' ').trim()
}

const MAX_REPLY_CHARS = 4000
const MAX_PARAMS = 10

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function oneOf<T extends string>(values: readonly T[], value: unknown): value is T {
  return typeof value === 'string' && (values as readonly string[]).includes(value)
}

/**
 * Checks a 2xx body against the backend contract (`AssistantCommandResponse`). Returns null
 * when anything is off, including `executed` not being exactly `false`: the page must never
 * show a reply it cannot trust.
 */
export function parseAssistantResponse(body: unknown): AssistantCommandResponse | null {
  if (!isRecord(body)) return null
  const { kind, reply, language, intent, params, missing, control_category, executed } = body
  if (executed !== false) return null
  if (!oneOf(ASSISTANT_REPLY_KINDS, kind)) return null
  if (typeof reply !== 'string' || !reply.trim() || reply.length > MAX_REPLY_CHARS) return null
  if (language !== 'vi' && language !== 'en') return null
  if (intent !== null && !oneOf(ASSISTANT_INTENTS, intent)) return null
  if (control_category !== null && !oneOf(CONTROL_CATEGORIES, control_category)) return null
  if (!isRecord(params)) return null
  const entries = Object.entries(params)
  if (entries.length > MAX_PARAMS) return null
  for (const [, v] of entries) {
    if (typeof v !== 'string' && typeof v !== 'boolean' && !(typeof v === 'number' && Number.isFinite(v))) {
      return null
    }
  }
  if (!Array.isArray(missing) || !missing.every((m) => typeof m === 'string')) return null
  return {
    kind,
    reply,
    language,
    intent,
    params: Object.fromEntries(entries) as AssistantCommandResponse['params'],
    missing: [...(missing as string[])],
    control_category,
    executed: false,
  }
}

export function replyInfo(res: AssistantCommandResponse): AssistantReplyInfo {
  return {
    kind: res.kind,
    language: res.language,
    intent: res.intent,
    params: res.params,
    missing: res.missing,
    controlCategory: res.control_category,
  }
}

export const INTENT_LABELS: Record<AssistantIntent, string> = {
  SEARCH_PLACE: 'Tìm địa điểm',
  GET_ROUTE: 'Tìm đường',
  START_NAVIGATION: 'Bắt đầu dẫn đường',
  GET_VEHICLE_STATUS: 'Xem trạng thái xe',
  SET_CLIMATE: 'Điều chỉnh điều hòa',
  SET_MEDIA_VOLUME: 'Điều chỉnh âm lượng',
  CREATE_REMINDER: 'Tạo nhắc nhở',
  GET_SCHEDULE: 'Xem lịch',
  SAVE_FAVORITE_PLACE: 'Lưu địa điểm yêu thích',
  GENERAL_QUESTION: 'Câu hỏi chung',
  UNKNOWN: 'Chưa xác định',
}

/** Labels for parameter names and for the backend's "one of" groups in `missing`. */
const PARAM_LABELS: Record<string, string> = {
  query: 'nội dung tìm',
  origin: 'điểm đi',
  destination: 'điểm đến',
  power: 'bật/tắt',
  temperature_c: 'nhiệt độ (°C)',
  volume: 'mức âm lượng',
  direction: 'hướng',
  step: 'bước',
  muted: 'tắt tiếng',
  title: 'nội dung nhắc',
  when: 'thời gian',
  date: 'ngày',
  place: 'địa điểm',
  label: 'nhóm',
  name: 'tên',
  climate_setting: 'bật/tắt hoặc nhiệt độ',
  volume_setting: 'mức âm lượng, tăng/giảm hoặc tắt tiếng',
}

export function paramLabel(name: string): string {
  return Object.hasOwn(PARAM_LABELS, name) ? PARAM_LABELS[name] : name
}

export function formatParamValue(value: string | number | boolean): string {
  if (typeof value === 'boolean') return value ? 'có' : 'không'
  return String(value)
}

/** Intents that would change something if they were ever executed (all are only recognised here). */
const ACTION_INTENTS: ReadonlySet<AssistantIntent> = new Set([
  'START_NAVIGATION',
  'SET_CLIMATE',
  'SET_MEDIA_VOLUME',
  'CREATE_REMINDER',
  'SAVE_FAVORITE_PLACE',
])

export function isActionIntent(intent: AssistantIntent | null): boolean {
  return intent !== null && ACTION_INTENTS.has(intent)
}
