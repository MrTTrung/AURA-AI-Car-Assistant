import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { MAX_COMMAND_LENGTH, type AssistantState, type ConversationMessage } from '../../types/assistant'
import { normalizeCommand, replyWithoutBrain } from '../../utils/assistantReply'
import { UNSUPPORTED_MESSAGES, recognitionErrorMessage } from '../../voice/recognition'
import { useSpeechRecognition, type RecognitionStatus } from '../../voice/useSpeechRecognition'
import { AssistantStatus } from './AssistantStatus'

export const MIC_PRIVACY_NOTICE =
  'Nhận dạng giọng nói có thể gửi âm thanh tới dịch vụ bên ngoài của trình duyệt để xử lý. Chỉ tiếp tục nếu bạn đồng ý.'

const STATE_FROM_RECOGNITION: Record<RecognitionStatus, AssistantState> = {
  idle: 'idle',
  starting: 'idle', // the microphone is not open yet (permission prompt)
  listening: 'listening',
  processing: 'processing',
  error: 'error',
  interrupted: 'interrupted',
}

interface Props {
  /** Test seam: where the Web Speech API is read from (defaults to `window`). */
  speechWindow?: object
}

/**
 * Assistant screen (Task 10). Text input plus push-to-talk Vietnamese speech
 * recognition (module 2): recognised text goes into the input box for review and is
 * only sent when the user presses "Gửi". The conversation and transcripts live only in
 * component state: never sent to the backend nor stored (localStorage, database).
 */
export function AssistantPage({ speechWindow }: Props) {
  const [messages, setMessages] = useState<ConversationMessage[]>([])
  const [draft, setDraft] = useState('')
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
  const active = speech.status === 'starting' || speech.status === 'listening' || speech.status === 'processing'

  useEffect(() => {
    const log = logRef.current
    if (log) log.scrollTop = log.scrollHeight
  }, [messages])

  useEffect(() => {
    if (askingConsent) agreeRef.current?.focus()
  }, [askingConsent])

  const command = normalizeCommand(draft)

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (!command) return
    const userId = nextId.current++
    const replyId = nextId.current++
    setMessages((prev) => [
      ...prev,
      { id: userId, role: 'user', text: command },
      { id: replyId, role: 'assistant', text: replyWithoutBrain(command) },
    ])
    setDraft('')
    setRecognised(false)
    speech.reset()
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
          onClick={() => setMessages([])}
          disabled={messages.length === 0}
        >
          Xóa hội thoại
        </button>
      </div>

      <p className="alert assistant-limits" data-testid="brain-notice">
        <strong>AI Brain chưa được tích hợp.</strong> AURA chỉ ghi nhận câu bạn nhập hoặc nói, chưa
        hiểu và chưa thực hiện lệnh nào (kể cả điều khiển xe hay tạo nhắc nhở). Hội thoại chỉ nằm
        trên màn hình này và không được lưu.
      </p>

      <section className="card" aria-labelledby="assistant-state-title">
        <h2 id="assistant-state-title" className="card-title">
          Trạng thái
        </h2>
        <AssistantStatus state={STATE_FROM_RECOGNITION[speech.status]} />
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
                </li>
              ))}
            </ul>
          )}
        </div>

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
          <button type="submit" className="btn-primary" disabled={!command}>
            Gửi
          </button>
        </form>
        <p id="mic-help" className="muted mic-help">
          {micHelp}
        </p>
      </section>
    </div>
  )
}
