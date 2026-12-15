/** Assistant pipeline states (CLAUDE.md §5.1 / §8). Names are shared with the backend later. */
export type AssistantState = 'idle' | 'listening' | 'processing' | 'speaking' | 'error' | 'interrupted'

export const ASSISTANT_STATES: { value: AssistantState; label: string; description: string }[] = [
  { value: 'idle', label: 'Sẵn sàng', description: 'Đang chờ câu lệnh.' },
  { value: 'listening', label: 'Đang nghe', description: 'Microphone đang thu giọng nói.' },
  { value: 'processing', label: 'Đang xử lý', description: 'Đang xử lý câu lệnh.' },
  { value: 'speaking', label: 'Đang nói', description: 'AURA đang đọc câu trả lời.' },
  { value: 'error', label: 'Lỗi', description: 'Đã xảy ra lỗi.' },
  { value: 'interrupted', label: 'Đã dừng', description: 'Đã dừng theo yêu cầu.' },
]

export interface ConversationMessage {
  id: number
  role: 'user' | 'assistant'
  text: string
  /** Set on replies from the Local AI Brain. */
  info?: AssistantReplyInfo
}

/** Longest command accepted from the text box. */
export const MAX_COMMAND_LENGTH = 500

/** Reply kinds of `POST /api/assistant/command` (backend `ReplyKind`, INVALID_INPUT is sent as 422). */
export const ASSISTANT_REPLY_KINDS = ['ANSWER', 'CLARIFY', 'NOT_EXECUTED', 'NOT_UNDERSTOOD', 'UNSUPPORTED'] as const
export type AssistantReplyKind = (typeof ASSISTANT_REPLY_KINDS)[number]

/** Validated intents (backend `Intent`, approved contract of Module 4.2b). */
export const ASSISTANT_INTENTS = [
  'SEARCH_PLACE',
  'GET_ROUTE',
  'START_NAVIGATION',
  'GET_VEHICLE_STATUS',
  'SET_CLIMATE',
  'SET_MEDIA_VOLUME',
  'CREATE_REMINDER',
  'GET_SCHEDULE',
  'SAVE_FAVORITE_PLACE',
  'GENERAL_QUESTION',
  'UNKNOWN',
] as const
export type AssistantIntent = (typeof ASSISTANT_INTENTS)[number]

/** Level 4 control categories refused by the backend guard. */
export const CONTROL_CATEGORIES = [
  'BRAKE',
  'THROTTLE_SPEED',
  'STEERING',
  'GEAR',
  'ENGINE',
  'DRIVING',
  'SAFETY_SYSTEM',
] as const
export type ControlCategory = (typeof CONTROL_CATEGORIES)[number]

/** Response of `POST /api/assistant/command` (backend `AssistantCommandResponse`). */
export interface AssistantCommandResponse {
  kind: AssistantReplyKind
  reply: string
  language: 'vi' | 'en'
  intent: AssistantIntent | null
  params: Record<string, string | number | boolean>
  missing: string[]
  control_category: ControlCategory | null
  /** Always false: the endpoint never executes any action. */
  executed: false
}

/** What a reply from the Local AI Brain carries besides its text. */
export interface AssistantReplyInfo {
  kind: AssistantReplyKind
  language: 'vi' | 'en'
  intent: AssistantIntent | null
  params: Record<string, string | number | boolean>
  missing: string[]
  controlCategory: ControlCategory | null
}

/** Connection to the Local AI Brain, as seen from the last request only (no polling). */
export type AiConnection = 'unknown' | 'ok' | 'ai_unavailable' | 'server_unavailable' | 'unauthenticated'
