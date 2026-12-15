import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { api } from '../../services/api'
import {
  MAX_COMMAND_LENGTH,
  type AiConnection,
  type AssistantReplyInfo,
  type AssistantState,
  type ConversationMessage,
} from '../../types/assistant'
import { CONNECTION_LABELS, describeAssistantError, isAbort, type AssistantFailure } from '../../utils/assistantErrors'
import {
  INTENT_LABELS,
  formatParamValue,
  normalizeCommand,
  paramLabel,
  replyInfo,
} from '../../utils/assistantReply'
import { UNSUPPORTED_MESSAGES, recognitionErrorMessage } from '../../voice/recognition'
import { synthesisErrorMessage } from '../../voice/synthesis'
import { useSpeechRecognition, type RecognitionStatus } from '../../voice/useSpeechRecognition'
import { useSpeechSynthesis } from '../../voice/useSpeechSynthesis'
import { AssistantStatus } from './AssistantStatus'

export const MIC_PRIVACY_NOTICE =
  'Nhận dạng giọng nói có thể gửi âm thanh tới dịch vụ bên ngoài của trình duyệt để xử lý. Chỉ tiếp tục nếu bạn đồng ý.'

export const NO_LOCAL_VOICE_NOTICE =
  'Máy tính chưa có giọng đọc tiếng Việt cục bộ. AURA vẫn có thể hiển thị câu trả lời bằng văn bản.'

const STATE_FROM_RECOGNITION: Record<RecognitionStatus, AssistantState> = {
  idle: 'idle',
  starting: 'idle', // the microphone is not open yet (permission prompt)
  listening: 'listening',
  processing: 'processing',
  error: 'error',
  interrupted: 'interrupted',
}

export const NOT_EXECUTED_NOTE =
  'Chưa thực hiện: AURA chỉ nhận diện yêu cầu, không điều khiển xe, không dẫn đường và không lưu dữ liệu.'

interface Props {
  /** Test seam: where the Web Speech APIs are read from (defaults to `window`). */
  speechWindow?: object
}

interface Failure extends AssistantFailure {
  command: string
}

function ReplyDetails({ info }: { info: AssistantReplyInfo }) {
  const recognised = info.intent !== null && info.intent !== 'GENERAL_QUESTION' && info.intent !== 'UNKNOWN'
  const params = Object.entries(info.params)
  const notExecuted = info.kind === 'NOT_EXECUTED' || info.kind === 'CLARIFY'
  return (
    <>
      {recognised && info.intent && (
        <p className="msg-meta" data-testid="reply-intent">
          Yêu cầu được nhận diện: <strong>{INTENT_LABELS[info.intent]}</strong>
        </p>
      )}
      {recognised && params.length > 0 && (
        <dl className="msg-params" data-testid="reply-params">
          {params.map(([name, value]) => (
            <div key={name}>
              <dt>{paramLabel(name)}:</dt>
              <dd>{formatParamValue(value)}</dd>
            </div>
          ))}
        </dl>
      )}
      {info.missing.length > 0 && (
        <p className="msg-meta" data-testid="reply-missing">
          Cần bổ sung: {info.missing.map(paramLabel).join(', ')}
        </p>
      )}
      {notExecuted && (
        <p className="msg-not-executed" data-testid="not-executed">
          {NOT_EXECUTED_NOTE}
        </p>
      )}
    </>
  )
}

/**
 * Assistant screen (Task 10). Text input, push-to-talk Vietnamese speech recognition
 * (module 2), on-demand reading of AURA's answers with a local Vietnamese voice
 * (module 3) and answers from the Local AI Brain (`POST /api/assistant/command`, Ollama on
 * this machine). Recognised text goes into the input box for review and is only sent when
 * the user presses "Gửi"; answers are only read when the user presses "Đọc câu trả lời".
 * The backend never executes anything and keeps no history; the conversation lives only in
 * component state and is never stored.
 */
export function AssistantPage({ speechWindow }: Props) {
  const [messages, setMessages] = useState<ConversationMessage[]>([])
  const [draft, setDraft] = useState('')
  const [pending, setPending] = useState(false)
  const [failure, setFailure] = useState<Failure | null>(null)
  const [connection, setConnection] = useState<AiConnection>('unknown')
  // In-flight request: blocks a second send in the same tick and is aborted on leave/clear.
  const inFlight = useRef<AbortController | null>(null)
  // Consent lasts while this screen is open; it is not stored anywhere.
  const [micConsent, setMicConsent] = useState(false)
  const [askingConsent, setAskingConsent] = useState(false)
  const [declined, setDeclined] = useState(false)
  const [recognised, setRecognised] = useState(false)
  const nextId = useRef(1)
  const logRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const agreeRef = useRef<HTMLButtonElement>(null)

  const onTranscript = useCallback((text: string) => {
    setDraft((prev) => {
      const before = prev.trimEnd()
      return (before ? `${before} ${text}` : text).slice(0, MAX_COMMAND_LENGTH)
    })
    setRecognised(true)
    inputRef.current?.focus()
  }, [])
  const speech = useSpeechRecognition({ onTranscript, win: speechWindow })
  const tts = useSpeechSynthesis({ win: speechWindow })
  const active = speech.status === 'starting' || speech.status === 'listening' || speech.status === 'processing'

  useEffect(() => {
    const log = logRef.current
    if (log) log.scrollTop = log.scrollHeight
  }, [messages])

  useEffect(() => {
    if (askingConsent) agreeRef.current?.focus()
  }, [askingConsent])

  // Leaving the screen cancels the request; its late answer is dropped.
  useEffect(
    () => () => {
      inFlight.current?.abort()
      inFlight.current = null
    },
    [],
  )

  const command = normalizeCommand(draft)

  /** One request at a time; a failure is shown, never retried automatically. */
  const ask = async (text: string) => {
    if (inFlight.current) return
    const controller = new AbortController()
    inFlight.current = controller
    setPending(true)
    setFailure(null)
    try {
      const res = await api.assistantCommand(text, controller.signal)
      if (controller.signal.aborted) return
      const replyId = nextId.current++
      setMessages((prev) => [...prev, { id: replyId, role: 'assistant', text: res.reply, info: replyInfo(res) }])
      setConnection('ok')
    } catch (err) {
      if (controller.signal.aborted || isAbort(err)) return
      const described = describeAssistantError(err)
      setFailure({ ...described, command: text })
      if (described.connection) setConnection(described.connection)
    } finally {
      if (inFlight.current === controller) {
        inFlight.current = null
        setPending(false)
      }
    }
  }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (!command || inFlight.current) return
    tts.stop() // a new question interrupts the answer being read
    const userId = nextId.current++
    setMessages((prev) => [...prev, { id: userId, role: 'user', text: command }])
    setDraft('')
    setRecognised(false)
    speech.reset()
    void ask(command)
  }

  const retry = () => {
    if (failure) void ask(failure.command)
  }

  const clearConversation = () => {
    tts.stop()
    inFlight.current?.abort()
    inFlight.current = null
    setPending(false)
    setFailure(null)
    setMessages([])
  }

  const startListening = () => {
    setDeclined(false)
    setRecognised(false)
    speech.start()
  }

  const onMicClick = () => {
    if (active) {
      speech.stop()
      return
    }
    tts.stop() // the user wants to talk: stop reading
    if (micConsent) startListening()
    else setAskingConsent(true)
  }

  const acceptConsent = () => {
    setMicConsent(true)
    setAskingConsent(false)
    startListening() // still inside the user's click
  }

  const declineConsent = () => {
    setAskingConsent(false)
    setDeclined(true)
    inputRef.current?.focus()
  }

  // Recognition in progress first, then the AI request, then reading, then any error left on screen.
  const assistantState: AssistantState =
    speech.status === 'listening' || speech.status === 'processing'
      ? STATE_FROM_RECOGNITION[speech.status]
      : pending
        ? 'processing'
        : tts.status === 'speaking'
          ? 'speaking'
          : speech.status === 'error' || speech.status === 'interrupted'
            ? STATE_FROM_RECOGNITION[speech.status]
            : tts.status === 'error' || failure
              ? 'error'
              : 'idle'

  const micLabel =
    speech.status === 'starting'
      ? 'Đang bật microphone'
      : speech.status === 'listening'
        ? 'Dừng nghe'
        : speech.status === 'processing'
          ? 'Đang xử lý giọng nói'
          : 'Bật microphone'
  const micHelp = speech.unsupported
    ? UNSUPPORTED_MESSAGES[speech.unsupported]
    : 'Nhấn micro rồi nói tiếng Việt. Nội dung nhận dạng được đưa vào ô nhập để bạn kiểm tra, sửa rồi bấm Gửi.'

  return (
    <div className="vehicles assistant-page">
      <div className="page-head">
        <h1>Trợ lý AURA</h1>
        <button
          type="button"
          className="btn-ghost"
          onClick={clearConversation}
          disabled={messages.length === 0 && !failure}
        >
          Xóa hội thoại
        </button>
      </div>

      <p className="alert assistant-limits" data-testid="brain-notice">
        <strong>AURA chỉ trả lời và tư vấn.</strong> Câu lệnh được AI cục bộ (Ollama trên máy này)
        phân tích; AURA <strong>chưa thực hiện</strong> hành động nào: không điều khiển xe, không dẫn
        đường, không tạo nhắc nhở. Hội thoại chỉ nằm trên màn hình này và không được lưu.
      </p>

      <section className="card" aria-labelledby="assistant-state-title">
        <h2 id="assistant-state-title" className="card-title">
          Trạng thái
        </h2>
        <AssistantStatus state={assistantState} />
        <p className="ai-connection" data-testid="ai-connection" data-connection={connection}>
          <span className="msg-author">AI cục bộ:</span> {CONNECTION_LABELS[connection]}
        </p>
      </section>

      <section className="card conversation-card" aria-labelledby="conversation-title">
        <h2 id="conversation-title" className="card-title">
          Hội thoại
        </h2>
        <div ref={logRef} className="conversation" role="log" aria-live="polite" aria-label="Hội thoại">
          {messages.length === 0 ? (
            <p className="muted">Chưa có hội thoại. Nhập hoặc nói câu lệnh bên dưới để bắt đầu.</p>
          ) : (
            <ul className="messages">
              {messages.map((m) => (
                <li key={m.id} className={m.role === 'user' ? 'msg msg-user' : 'msg msg-aura'}>
                  <span className="msg-author">{m.role === 'user' ? 'Bạn' : 'AURA'}</span>
                  <p>{m.text}</p>
                  {m.info && <ReplyDetails info={m.info} />}
                  {m.role === 'assistant' &&
                    (tts.activeId === m.id ? (
                      <div className="msg-actions">
                        <span className="speaking-label" data-testid="speaking-label">
                          {tts.status === 'speaking' ? 'Đang đọc' : 'Đang chuẩn bị đọc…'}
                        </span>
                        <button type="button" className="btn-small" onClick={tts.stop}>
                          Dừng đọc
                        </button>
                      </div>
                    ) : (
                      <div className="msg-actions">
                        <button
                          type="button"
                          className="btn-small"
                          onClick={() => tts.speak(m.id, m.text)}
                          disabled={!tts.voice}
                          aria-describedby="tts-info"
                        >
                          Đọc câu trả lời
                        </button>
                      </div>
                    ))}
                </li>
              ))}
            </ul>
          )}
          {pending && (
            <p className="msg-thinking" data-testid="thinking">
              AURA đang suy nghĩ… (AI cục bộ có thể mất vài chục giây)
            </p>
          )}
        </div>

        {failure && (
          <div className="alert assistant-error" role="alert" data-testid="assistant-error">
            <p>{failure.message}</p>
            {failure.correlationId && (
              <p className="muted" data-testid="assistant-error-id">
                Mã tra cứu log: {failure.correlationId}
              </p>
            )}
            {failure.retry && (
              <button type="button" className="btn-small" onClick={retry} disabled={pending}>
                Thử lại
              </button>
            )}
          </div>
        )}

        {askingConsent && (
          <div className="mic-consent" role="group" aria-labelledby="mic-consent-title">
            <p id="mic-consent-title" className="mic-consent-text">
              {MIC_PRIVACY_NOTICE}
            </p>
            <div className="btn-row">
              <button ref={agreeRef} type="button" className="btn-primary" onClick={acceptConsent}>
                Đồng ý và bật microphone
              </button>
              <button type="button" className="btn-ghost" onClick={declineConsent}>
                Không, tôi sẽ nhập văn bản
              </button>
            </div>
          </div>
        )}

        {active && (
          <div className="listening-panel" data-testid="listening-panel">
            <p className="listening-text" aria-live="polite">
              <span className="msg-author">
                {speech.status === 'starting'
                  ? 'Đang bật microphone…'
                  : speech.status === 'processing'
                    ? 'Đang xử lý giọng nói…'
                    : 'Đang nghe…'}
              </span>
              {speech.interim && <span data-testid="interim-transcript">{speech.interim}</span>}
            </p>
            <button type="button" className="btn-ghost" onClick={speech.cancel}>
              Hủy nghe
            </button>
          </div>
        )}

        {speech.error && (
          <p className="alert" role="alert" data-testid="speech-error">
            {recognitionErrorMessage(speech.error)}
          </p>
        )}
        {tts.error && (
          <p className="alert" role="alert" data-testid="tts-error">
            {synthesisErrorMessage(tts.error)}
          </p>
        )}
        {declined && (
          <p className="muted" role="status">
            Microphone chưa được bật. Bạn có thể nhập câu lệnh vào ô văn bản.
          </p>
        )}
        {recognised && !active && (
          <p className="muted" role="status" data-testid="recognised-hint">
            Đã nhận dạng giọng nói. Kiểm tra và sửa nội dung trong ô nhập, rồi bấm Gửi.
          </p>
        )}

        <form className="composer" onSubmit={submit}>
          <button
            type="button"
            className={active ? 'mic-button mic-active' : 'mic-button'}
            onClick={onMicClick}
            disabled={speech.unsupported !== null || speech.status === 'starting' || speech.status === 'processing'}
            aria-label={micLabel}
            aria-describedby="mic-help"
          >
            <svg className="mic-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
              <rect x="9" y="3" width="6" height="11" rx="3" />
              <path d="M6 11a6 6 0 0 0 12 0M12 17v4M8.5 21h7" />
            </svg>
            <span className="mic-text">{speech.status === 'listening' ? 'Dừng' : 'Micro'}</span>
          </button>
          <input
            ref={inputRef}
            type="text"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            maxLength={MAX_COMMAND_LENGTH}
            placeholder="Nhập câu lệnh, ví dụ: Nhắc tôi thay dầu ngày mai"
            aria-label="Câu lệnh cho AURA"
            autoComplete="off"
          />
          <button type="submit" className="btn-primary" disabled={!command || pending} aria-busy={pending}>
            Gửi
          </button>
        </form>
        <p id="mic-help" className="muted mic-help">
          {micHelp}
        </p>

        <div id="tts-info" className="tts-info" data-testid="tts-info">
          {tts.voice ? (
            <p className="muted">
              Giọng đọc cục bộ: <strong>{tts.voice.name}</strong>. Câu trả lời chỉ được đọc khi bạn
              bấm “Đọc câu trả lời”.
            </p>
          ) : tts.status === 'unsupported' ? (
            <p className="muted">
              Trình duyệt này không hỗ trợ đọc câu trả lời bằng giọng nói. AURA vẫn hiển thị câu trả
              lời bằng văn bản.
            </p>
          ) : tts.status === 'loading' ? (
            <>
              <p className="muted">Đang chờ trình duyệt cung cấp danh sách giọng đọc…</p>
              <button type="button" className="btn-ghost" onClick={tts.reloadVoices}>
                Tải lại danh sách giọng đọc
              </button>
            </>
          ) : (
            <>
              <p className="tts-missing">{NO_LOCAL_VOICE_NOTICE}</p>
              <p className="muted">Cài giọng đọc tiếng Việt trên Windows:</p>
              <ol className="tts-steps muted">
                <li>Mở Settings (Cài đặt) → Time &amp; language (Thời gian và ngôn ngữ) → Speech (Giọng nói).</li>
                <li>Ở mục Manage voices (Quản lý giọng nói), chọn Add voices (Thêm giọng nói), chọn Vietnamese (Tiếng Việt) rồi cài đặt.</li>
                <li>Đóng hẳn trình duyệt rồi mở lại, vào lại trang Trợ lý và bấm “Tải lại danh sách giọng đọc”.</li>
              </ol>
              <p className="muted">
                AURA không dùng các giọng đọc trực tuyến (thường có chữ “Online” trong tên), vì chúng gửi
                nội dung câu trả lời ra ngoài máy.
              </p>
              <button type="button" className="btn-ghost" onClick={tts.reloadVoices}>
                Tải lại danh sách giọng đọc
              </button>
            </>
          )}
        </div>
      </section>
    </div>
  )
}
