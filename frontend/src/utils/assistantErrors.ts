import { ApiError, CLIENT_ERROR_CODES, INVALID_RESPONSE_CODE } from '../services/api'
import type { AiConnection } from '../types/assistant'

export interface AssistantFailure {
  /** Fixed Vietnamese text: never the raw backend/Ollama error. */
  message: string
  /** Whether resending the same command by hand may help. */
  retry: boolean
  /** New AI connection status to show, or null to keep the current one. */
  connection: AiConnection | null
  /** Correlation ID to look up in the backend log, when one came back. */
  correlationId: string | null
}

export const CONNECTION_LABELS: Record<AiConnection, string> = {
  unknown: 'Chưa kiểm tra. Trạng thái được cập nhật sau mỗi câu lệnh.',
  ok: 'Đã phản hồi ở câu lệnh gần nhất (Ollama trên máy này).',
  ai_unavailable: 'Không phản hồi ở câu lệnh gần nhất.',
  server_unavailable: 'Không liên lạc được với máy chủ AURA ở câu lệnh gần nhất.',
  unauthenticated: 'Máy chủ AURA từ chối vì chưa xác thực.',
}

export const ERROR_TEXT = {
  unauthenticated:
    'Máy chủ AURA từ chối vì chưa xác thực (401). Hiện AURA chỉ có tài khoản phát triển: backend phải chạy với AURA_ENV=development và đã kết nối database. Đăng nhập cho môi trường khác chưa được triển khai.',
  invalid:
    'Câu lệnh không hợp lệ: trống, dài quá 500 ký tự hoặc có ký tự không được phép. Hãy sửa rồi gửi lại.',
  aiUnavailable:
    'AI cục bộ (Ollama trên máy này) chưa sẵn sàng. Hãy kiểm tra Ollama đang chạy và đã có model, rồi bấm “Thử lại”.',
  serverUnavailable: 'Máy chủ AURA tạm thời không khả dụng (ví dụ database chưa sẵn sàng). Hãy thử lại sau.',
  aiTimeout: 'AI cục bộ không trả lời kịp. Bấm “Thử lại” để gửi lại câu lệnh.',
  serverError: 'Máy chủ AURA gặp lỗi khi xử lý câu lệnh. Bấm “Thử lại”; nếu vẫn lỗi, hãy kiểm tra log backend.',
  network: 'Không kết nối được máy chủ AURA. Kiểm tra backend đang chạy rồi bấm “Thử lại”.',
  clientTimeout: 'Quá thời gian chờ máy chủ AURA. Bấm “Thử lại” để gửi lại câu lệnh.',
  badResponse: 'Máy chủ AURA trả về phản hồi không hợp lệ nên AURA không hiển thị. Bấm “Thử lại”.',
} as const

/** Longest guard message shown as-is from a 422 `invalid_command` (backend template text). */
const MAX_GUARD_TEXT = 300

export function describeAssistantError(err: unknown): AssistantFailure {
  const e = err instanceof ApiError ? err : null
  const correlationId = e?.correlationId ?? null
  const fail = (message: string, retry: boolean, connection: AiConnection | null): AssistantFailure => ({
    message,
    retry,
    connection,
    correlationId,
  })
  if (!e) return fail(ERROR_TEXT.serverError, true, 'server_unavailable')
  if (e.status === null) {
    return e.code === CLIENT_ERROR_CODES.timeout
      ? fail(ERROR_TEXT.clientTimeout, true, 'server_unavailable')
      : fail(ERROR_TEXT.network, true, 'server_unavailable')
  }
  if (e.code === INVALID_RESPONSE_CODE) return fail(ERROR_TEXT.badResponse, true, 'server_unavailable')
  switch (e.status) {
    case 401:
      return fail(ERROR_TEXT.unauthenticated, false, 'unauthenticated')
    case 422: {
      // The guard's own message (e.g. "only punctuation") is a fixed backend template.
      const guardText = e.code === 'invalid_command' && e.message.length <= MAX_GUARD_TEXT ? e.message : null
      return fail(guardText ?? ERROR_TEXT.invalid, false, null) // the AI was not asked
    }
    case 503:
      return e.code === 'local_llm_unavailable'
        ? fail(ERROR_TEXT.aiUnavailable, true, 'ai_unavailable')
        : fail(ERROR_TEXT.serverUnavailable, true, 'server_unavailable')
    case 504:
      return e.code === 'local_llm_timeout'
        ? fail(ERROR_TEXT.aiTimeout, true, 'ai_unavailable')
        : fail(ERROR_TEXT.clientTimeout, true, 'server_unavailable')
    default:
      return fail(ERROR_TEXT.serverError, true, 'server_unavailable')
  }
}

export function isAbort(err: unknown): boolean {
  return err instanceof ApiError && err.code === CLIENT_ERROR_CODES.aborted
}
