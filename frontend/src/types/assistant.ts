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
}

/** Longest command accepted from the text box. */
export const MAX_COMMAND_LENGTH = 500
