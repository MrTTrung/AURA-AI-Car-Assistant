import { useEffect, useRef, useState, type FormEvent } from 'react'
import { MAX_COMMAND_LENGTH, type AssistantState, type ConversationMessage } from '../../types/assistant'
import { normalizeCommand, replyWithoutBrain } from '../../utils/assistantReply'
import { AssistantStatus } from './AssistantStatus'

/**
 * Assistant screen (Task 10, module 1): conversation, text input and a microphone
 * button that is not wired yet. The conversation lives only in this component's
 * state: it is never sent to the backend nor stored (localStorage, database).
 */
export function AssistantPage() {
  const [state] = useState<AssistantState>('idle')
  const [messages, setMessages] = useState<ConversationMessage[]>([])
  const [draft, setDraft] = useState('')
  const nextId = useRef(1)
  const logRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const log = logRef.current
    if (log) log.scrollTop = log.scrollHeight
  }, [messages])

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
  }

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
        <strong>AI Brain chưa được tích hợp.</strong> AURA chỉ ghi nhận câu bạn nhập, chưa hiểu và
        chưa thực hiện lệnh nào (kể cả điều khiển xe hay tạo nhắc nhở). Hội thoại chỉ nằm trên màn
        hình này và không được lưu.
      </p>

      <section className="card" aria-labelledby="assistant-state-title">
        <h2 id="assistant-state-title" className="card-title">
          Trạng thái
        </h2>
        <AssistantStatus state={state} />
      </section>

      <section className="card conversation-card" aria-labelledby="conversation-title">
        <h2 id="conversation-title" className="card-title">
          Hội thoại
        </h2>
        <div ref={logRef} className="conversation" role="log" aria-live="polite" aria-label="Hội thoại">
          {messages.length === 0 ? (
            <p className="muted">Chưa có hội thoại. Nhập câu lệnh bên dưới để bắt đầu.</p>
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

        <form className="composer" onSubmit={submit}>
          <button
            type="button"
            className="mic-button"
            disabled
            aria-label="Bật microphone"
            aria-describedby="mic-help"
            title="Microphone chưa được bật"
          >
            <svg className="mic-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
              <rect x="9" y="3" width="6" height="11" rx="3" />
              <path d="M6 11a6 6 0 0 0 12 0M12 17v4M8.5 21h7" />
            </svg>
            <span className="mic-text">Micro</span>
          </button>
          <input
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
          Microphone chưa được bật: nhận dạng giọng nói sẽ được bổ sung ở bước tiếp theo.
        </p>
      </section>
    </div>
  )
}
