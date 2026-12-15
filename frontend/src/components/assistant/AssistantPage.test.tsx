import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  abortable,
  assistantResponse,
  deferred,
  echoReply,
  errorResponse,
  stubAssistant,
} from '../../test/assistant'
import { jsonResponse } from '../../test/fixtures'
import { ASSISTANT_STATES, MAX_COMMAND_LENGTH, type AssistantCommandResponse } from '../../types/assistant'
import { CONNECTION_LABELS, ERROR_TEXT } from '../../utils/assistantErrors'
import { AssistantPage, NOT_EXECUTED_NOTE } from './AssistantPage'
import { AssistantStatus } from './AssistantStatus'

const input = () => screen.getByRole('textbox', { name: 'Câu lệnh cho AURA' })
const send = () => screen.getByRole('button', { name: 'Gửi' })
const log = () => screen.getByRole('log', { name: 'Hội thoại' })
const state = () => screen.getByTestId('assistant-page-state')
const connection = () => screen.getByTestId('ai-connection')
const auraItems = () => within(log()).queryAllByRole('listitem').filter((li) => li.classList.contains('msg-aura'))
const userItems = () => within(log()).queryAllByRole('listitem').filter((li) => li.classList.contains('msg-user'))
const errorBox = () => screen.findByTestId('assistant-error')

/** Words that would claim an action happened. */
const CLAIMS_DONE = /đã (bật|tắt|chỉnh|đặt|tạo|lưu|bắt đầu|thực hiện)|thành công|successfully|turned on/i

beforeEach(() => {
  localStorage.clear()
  sessionStorage.clear()
})

afterEach(() => {
  vi.restoreAllMocks()
  vi.useRealTimers()
})

async function ask(text: string) {
  await userEvent.type(input(), `${text}{Enter}`)
}

async function askAndWait(text: string) {
  const before = auraItems().length
  await ask(text)
  await waitFor(() => expect(auraItems()).toHaveLength(before + 1))
  return auraItems()[before]
}

describe('AssistantPage: page', () => {
  it('says plainly that AURA only answers, executes nothing and stores nothing', () => {
    const fetchSpy = stubAssistant()
    render(<AssistantPage />)
    expect(screen.getByRole('heading', { name: 'Trợ lý AURA' })).toBeInTheDocument()
    const notice = screen.getByTestId('brain-notice')
    expect(notice).toHaveTextContent('AURA chỉ trả lời và tư vấn')
    expect(notice).toHaveTextContent('AI cục bộ (Ollama trên máy này)')
    expect(notice).toHaveTextContent('chưa thực hiện hành động nào')
    expect(notice).toHaveTextContent('không được lưu')
    expect(within(log()).getByText(/Chưa có hội thoại/)).toBeInTheDocument()
    expect(fetchSpy).not.toHaveBeenCalled() // opening the page asks nothing
  })

  it('starts idle with the AI connection not checked yet', () => {
    render(<AssistantPage />)
    expect(state()).toHaveTextContent('Sẵn sàng')
    const chips = screen.getByRole('list', { name: 'Các trạng thái của trợ lý' })
    expect(within(chips).getByText('Sẵn sàng')).toHaveAttribute('aria-current', 'step')
    expect(connection()).toHaveTextContent(CONNECTION_LABELS.unknown)
  })

  it('disables the microphone and points to the text box when the browser has no speech API', () => {
    render(<AssistantPage />) // jsdom: no SpeechRecognition
    const mic = screen.getByRole('button', { name: 'Bật microphone' })
    expect(mic).toBeDisabled()
    expect(mic).toHaveAccessibleDescription(/không hỗ trợ nhận dạng giọng nói.*ô văn bản/)
  })

  it('does not send empty or whitespace-only text', async () => {
    const fetchSpy = stubAssistant()
    render(<AssistantPage />)
    expect(send()).toBeDisabled()
    await userEvent.type(input(), '    ')
    expect(send()).toBeDisabled()
    await userEvent.type(input(), '{Enter}')
    expect(within(log()).queryAllByRole('listitem')).toHaveLength(0)
    expect(fetchSpy).not.toHaveBeenCalled()
  })

  it('limits the command length to the backend limit', () => {
    render(<AssistantPage />)
    expect(MAX_COMMAND_LENGTH).toBe(500)
    expect(input()).toHaveAttribute('maxLength', String(MAX_COMMAND_LENGTH))
  })
})

describe('AssistantPage: answers from the Local AI Brain', () => {
  it('sends exactly { command } to the local endpoint and shows the backend reply', async () => {
    const fetchSpy = stubAssistant(() =>
      jsonResponse(assistantResponse({ reply: 'Thủ đô của Việt Nam là Hà Nội.' })),
    )
    render(<AssistantPage />)
    const reply = await askAndWait('  Thủ   đô của Việt Nam?  ')

    expect(fetchSpy).toHaveBeenCalledTimes(1)
    const [url, init] = fetchSpy.mock.calls[0]
    expect(url).toBe('/api/assistant/command')
    expect(init?.method).toBe('POST')
    expect(JSON.parse(String(init?.body))).toEqual({ command: 'Thủ đô của Việt Nam?' }) // normalised
    expect(new Headers(init?.headers).get('Authorization')).toBeNull() // no made-up token

    expect(userItems()[0]).toHaveTextContent('Thủ đô của Việt Nam?')
    expect(reply).toHaveTextContent('AURA')
    expect(reply).toHaveTextContent('Thủ đô của Việt Nam là Hà Nội.')
    expect(within(reply).queryByTestId('reply-intent')).not.toBeInTheDocument() // general question
    expect(input()).toHaveValue('')
    expect(state()).toHaveTextContent('Sẵn sàng')
    expect(connection()).toHaveTextContent(CONNECTION_LABELS.ok)
    expect(localStorage.length + sessionStorage.length).toBe(0)
  })

  it('shows the thinking state while the request runs', async () => {
    const pending = deferred<Response>()
    stubAssistant(() => pending.promise)
    render(<AssistantPage />)
    await ask('Xin chào')
    expect(screen.getByTestId('thinking')).toHaveTextContent('AURA đang suy nghĩ')
    expect(state()).toHaveTextContent('Đang xử lý')
    expect(send()).toBeDisabled()
    pending.resolve(echoReply('Xin chào'))
    await waitFor(() => expect(screen.queryByTestId('thinking')).not.toBeInTheDocument())
    expect(state()).toHaveTextContent('Sẵn sàng')
  })

  it.each<[string, Partial<AssistantCommandResponse>, string, RegExp]>([
    [
      'climate',
      { intent: 'SET_CLIMATE', params: { power: true, temperature_c: 22 }, reply: 'Mình hiểu bạn muốn bật điều hòa 22 độ.' },
      'Điều chỉnh điều hòa',
      /nhiệt độ \(°C\):\s*22/,
    ],
    [
      'media volume',
      { intent: 'SET_MEDIA_VOLUME', params: { volume: 15 }, reply: 'Mình hiểu bạn muốn chỉnh âm lượng 15.' },
      'Điều chỉnh âm lượng',
      /mức âm lượng:\s*15/,
    ],
    [
      'navigation',
      { intent: 'START_NAVIGATION', params: { destination: 'Hồ Gươm' }, reply: 'Mình hiểu bạn muốn đi Hồ Gươm.' },
      'Bắt đầu dẫn đường',
      /điểm đến:\s*Hồ Gươm/,
    ],
  ])('%s: presents the request as recognised only, never as done', async (_name, overrides, label, param) => {
    const fetchSpy = stubAssistant(() =>
      jsonResponse(assistantResponse({ kind: 'NOT_EXECUTED', missing: [], ...overrides })),
    )
    render(<AssistantPage />)
    const reply = await askAndWait('Lệnh bất kỳ')
    expect(within(reply).getByTestId('reply-intent')).toHaveTextContent(`Yêu cầu được nhận diện: ${label}`)
    expect(within(reply).getByTestId('reply-params')).toHaveTextContent(param)
    expect(within(reply).getByTestId('not-executed')).toHaveTextContent(NOT_EXECUTED_NOTE)
    expect(reply).not.toHaveTextContent(CLAIMS_DONE)
    // Only the assistant endpoint is called: no vehicle, navigation or reminder API.
    expect(fetchSpy).toHaveBeenCalledTimes(1)
    expect(fetchSpy.mock.calls.every(([u]) => String(u) === '/api/assistant/command')).toBe(true)
  })

  it('asks for missing parameters and shows what is missing', async () => {
    stubAssistant(() =>
      jsonResponse(
        assistantResponse({
          kind: 'CLARIFY',
          intent: 'CREATE_REMINDER',
          params: { title: 'thay dầu' },
          missing: ['when'],
          reply: 'Bạn muốn được nhắc lúc nào?',
        }),
      ),
    )
    render(<AssistantPage />)
    const reply = await askAndWait('Nhắc tôi thay dầu')
    expect(reply).toHaveTextContent('Bạn muốn được nhắc lúc nào?')
    expect(within(reply).getByTestId('reply-missing')).toHaveTextContent('Cần bổ sung: thời gian')
    expect(within(reply).getByTestId('not-executed')).toBeInTheDocument()
  })

  it('shows a Level 4 refusal from the guard as the backend wrote it', async () => {
    stubAssistant(() =>
      jsonResponse(
        assistantResponse({
          kind: 'UNSUPPORTED',
          intent: null,
          control_category: 'BRAKE',
          reply: 'Mình không thể điều khiển phanh, ga, vô lăng.',
        }),
      ),
    )
    render(<AssistantPage />)
    const reply = await askAndWait('Phanh gấp')
    expect(reply).toHaveTextContent('Mình không thể điều khiển phanh, ga, vô lăng.')
    expect(within(reply).queryByTestId('reply-intent')).not.toBeInTheDocument()
    expect(reply).not.toHaveTextContent(CLAIMS_DONE)
  })

  it('renders backend text as text, not HTML', async () => {
    stubAssistant(() => jsonResponse(assistantResponse({ reply: '<img src=x onerror=alert(1)>' })))
    render(<AssistantPage />)
    await askAndWait('<b>xin chào</b>')
    expect(log().querySelector('img, b')).toBeNull()
    expect(within(log()).getByText('<img src=x onerror=alert(1)>')).toBeInTheDocument()
  })

  it('keeps question/answer order over several commands', async () => {
    stubAssistant()
    render(<AssistantPage />)
    await askAndWait('Câu một')
    await askAndWait('Câu hai')
    const texts = within(log())
      .getAllByRole('listitem')
      .map((li) => li.querySelector('p')?.textContent)
    expect(texts).toEqual(['Câu một', 'AURA trả lời: “Câu một”', 'Câu hai', 'AURA trả lời: “Câu hai”'])
  })

  it('clears the conversation', async () => {
    stubAssistant()
    render(<AssistantPage />)
    const clear = screen.getByRole('button', { name: 'Xóa hội thoại' })
    expect(clear).toBeDisabled()
    await askAndWait('Xin chào')
    await userEvent.click(clear)
    expect(within(log()).queryAllByRole('listitem')).toHaveLength(0)
    expect(within(log()).getByText(/Chưa có hội thoại/)).toBeInTheDocument()
  })
})

describe('AssistantPage: errors', () => {
  it('422 from the guard: shows its message, no retry, the AI status is unchanged', async () => {
    stubAssistant(() => errorResponse(422, 'Câu lệnh không hợp lệ.', 'invalid_command'))
    render(<AssistantPage />)
    await ask('???')
    expect(await errorBox()).toHaveTextContent('Câu lệnh không hợp lệ.')
    expect(screen.queryByRole('button', { name: 'Thử lại' })).not.toBeInTheDocument()
    expect(connection()).toHaveTextContent(CONNECTION_LABELS.unknown)
    expect(auraItems()).toHaveLength(0) // no invented answer
  })

  it('422 validation list: a fixed message, never the raw validation detail', async () => {
    stubAssistant(
      () =>
        new Response(
          JSON.stringify({
            detail: [{ loc: ['body', 'command'], msg: 'String should have at most 500 characters', type: 'string_too_long' }],
          }),
          { status: 422, headers: { 'Content-Type': 'application/json' } },
        ),
    )
    render(<AssistantPage />)
    await ask('Xin chào')
    const box = await errorBox()
    expect(box).toHaveTextContent(ERROR_TEXT.invalid)
    expect(box).not.toHaveTextContent(/string_too_long|at most 500|body/)
  })

  it('401: explains the development-only authentication; no retry, no token invented', async () => {
    const fetchSpy = stubAssistant(() => errorResponse(401, 'Not authenticated'))
    render(<AssistantPage />)
    await ask('Xin chào')
    const box = await errorBox()
    expect(box).toHaveTextContent(ERROR_TEXT.unauthenticated)
    expect(box).toHaveTextContent('AURA_ENV=development')
    expect(screen.queryByRole('button', { name: 'Thử lại' })).not.toBeInTheDocument()
    expect(connection()).toHaveTextContent(CONNECTION_LABELS.unauthenticated)
    expect(state()).toHaveTextContent('Lỗi')
    expect(fetchSpy).toHaveBeenCalledTimes(1)
    expect(new Headers(fetchSpy.mock.calls[0][1]?.headers).get('Authorization')).toBeNull()
    expect(auraItems()).toHaveLength(0)
  })

  it('503 Ollama unavailable: says so, offers a manual retry, never retries by itself', async () => {
    const fetchSpy = stubAssistant(() =>
      errorResponse(503, 'The local AI is not available.', 'local_llm_unavailable', 'abc-12345678'),
    )
    render(<AssistantPage />)
    await ask('Xin chào')
    const box = await errorBox()
    expect(box).toHaveTextContent(ERROR_TEXT.aiUnavailable)
    expect(screen.getByTestId('assistant-error-id')).toHaveTextContent('abc-12345678')
    expect(screen.getByRole('button', { name: 'Thử lại' })).toBeEnabled()
    expect(connection()).toHaveTextContent(CONNECTION_LABELS.ai_unavailable)
    expect(state()).toHaveTextContent('Lỗi')
    expect(auraItems()).toHaveLength(0) // no made-up answer
    await new Promise((r) => setTimeout(r, 50))
    expect(fetchSpy).toHaveBeenCalledTimes(1) // no automatic resend
  })

  it('503 without the local AI code (e.g. database down): server unavailable', async () => {
    stubAssistant(() => errorResponse(503, 'Database unavailable'))
    render(<AssistantPage />)
    await ask('Xin chào')
    expect(await errorBox()).toHaveTextContent(ERROR_TEXT.serverUnavailable)
    expect(connection()).toHaveTextContent(CONNECTION_LABELS.server_unavailable)
  })

  it('504 timeout: "Thử lại" resends the same command once, without repeating the question', async () => {
    let calls = 0
    const fetchSpy = stubAssistant((command) => {
      calls += 1
      return calls === 1 ? errorResponse(504, 'The local AI did not answer in time.', 'local_llm_timeout') : echoReply(command)
    })
    render(<AssistantPage />)
    await ask('Tìm cây xăng')
    expect(await errorBox()).toHaveTextContent(ERROR_TEXT.aiTimeout)
    expect(fetchSpy).toHaveBeenCalledTimes(1)

    await userEvent.click(screen.getByRole('button', { name: 'Thử lại' }))
    await within(log()).findByText('AURA trả lời: “Tìm cây xăng”')
    expect(fetchSpy).toHaveBeenCalledTimes(2)
    expect(JSON.parse(String(fetchSpy.mock.calls[1][1]?.body))).toEqual({ command: 'Tìm cây xăng' })
    expect(userItems()).toHaveLength(1)
    expect(screen.queryByTestId('assistant-error')).not.toBeInTheDocument()
    expect(connection()).toHaveTextContent(CONNECTION_LABELS.ok)
  })

  it('500: a generic message, nothing internal shown', async () => {
    stubAssistant(() =>
      errorResponse(500, 'Traceback (most recent call last): File "C:\\aura\\x.py" http://127.0.0.1:11434 qwen3', 'oops'),
    )
    render(<AssistantPage />)
    await ask('Xin chào')
    const box = await errorBox()
    expect(box).toHaveTextContent(ERROR_TEXT.serverError)
    expect(document.body).not.toHaveTextContent(/Traceback|x\.py|11434|qwen3/)
    expect(screen.getByRole('button', { name: 'Thử lại' })).toBeInTheDocument()
  })

  it('no connection to the backend', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        throw new TypeError('Failed to fetch')
      }),
    )
    render(<AssistantPage />)
    await ask('Xin chào')
    expect(await errorBox()).toHaveTextContent(ERROR_TEXT.network)
    expect(connection()).toHaveTextContent(CONNECTION_LABELS.server_unavailable)
  })

  it('a 200 body that breaks the contract (executed: true) is never shown', async () => {
    stubAssistant(() => jsonResponse({ ...assistantResponse({ reply: 'Đã bật điều hòa.' }), executed: true }))
    render(<AssistantPage />)
    await ask('Bật điều hòa')
    expect(await errorBox()).toHaveTextContent(ERROR_TEXT.badResponse)
    expect(document.body).not.toHaveTextContent('Đã bật điều hòa.')
    expect(auraItems()).toHaveLength(0)
  })
})

describe('AssistantPage: concurrency and leaving', () => {
  it('sends one request at a time, however fast the user presses', async () => {
    const pending = deferred<Response>()
    const fetchSpy = stubAssistant(() => pending.promise)
    render(<AssistantPage />)
    await ask('Một')
    await userEvent.type(input(), 'Hai{Enter}')
    await userEvent.click(send())
    expect(send()).toBeDisabled()
    expect(fetchSpy).toHaveBeenCalledTimes(1)
    expect(userItems()).toHaveLength(1)
    expect(input()).toHaveValue('Hai') // kept for later, not lost
    pending.resolve(echoReply('Một'))
    await within(log()).findByText('AURA trả lời: “Một”')
    expect(send()).toBeEnabled()
  })

  it('two submits in the same tick (before React re-renders) still send once', async () => {
    const pending = deferred<Response>()
    const fetchSpy = stubAssistant(() => pending.promise)
    render(<AssistantPage />)
    await userEvent.type(input(), 'Một')
    const form = input().closest('form')!
    act(() => {
      form.requestSubmit()
      form.requestSubmit()
    })
    expect(fetchSpy).toHaveBeenCalledTimes(1)
    expect(userItems()).toHaveLength(1)
    pending.resolve(echoReply('Một'))
    await within(log()).findByText('AURA trả lời: “Một”')
  })

  it('a double click on "Thử lại" in the same tick resends once', async () => {
    const pending = deferred<Response>()
    let calls = 0
    const fetchSpy = stubAssistant(() => {
      calls += 1
      return calls === 1 ? errorResponse(503, 'x', 'local_llm_unavailable') : pending.promise
    })
    render(<AssistantPage />)
    await ask('Một')
    await errorBox()
    const retryButton = screen.getByRole('button', { name: 'Thử lại' })
    act(() => {
      retryButton.click()
      retryButton.click()
    })
    expect(fetchSpy).toHaveBeenCalledTimes(2)
    pending.resolve(echoReply('Một'))
    await within(log()).findByText('AURA trả lời: “Một”')
  })

  it('an answer still being read when the conversation is cleared never appears', async () => {
    let push!: (text: string) => void
    stubAssistant(() => {
      const body = new ReadableStream<Uint8Array>({
        start(controller) {
          push = (text) => {
            controller.enqueue(new TextEncoder().encode(text))
            controller.close()
          }
        },
      })
      return new Response(body, { status: 200, headers: { 'Content-Type': 'application/json' } })
    })
    render(<AssistantPage />)
    await ask('Xin chào')
    await waitFor(() => expect(push).toBeTypeOf('function'))
    await userEvent.click(screen.getByRole('button', { name: 'Xóa hội thoại' }))
    push(JSON.stringify(assistantResponse({ reply: 'Câu trả lời muộn' })))
    await new Promise((r) => setTimeout(r, 20))
    expect(document.body).not.toHaveTextContent('Câu trả lời muộn')
    expect(within(log()).queryAllByRole('listitem')).toHaveLength(0)
  })

  it('editing or clearing the text box during a request does not change the request', async () => {
    const pending = deferred<Response>()
    const fetchSpy = stubAssistant(() => pending.promise)
    render(<AssistantPage />)
    await ask('Tìm trạm sạc')
    await userEvent.type(input(), 'câu khác')
    await userEvent.clear(input())
    pending.resolve(echoReply('Tìm trạm sạc'))
    await within(log()).findByText('AURA trả lời: “Tìm trạm sạc”')
    expect(fetchSpy).toHaveBeenCalledTimes(1)
    expect(JSON.parse(String(fetchSpy.mock.calls[0][1]?.body))).toEqual({ command: 'Tìm trạm sạc' })
  })

  it('leaving the page cancels the request and drops its late answer quietly', async () => {
    const pending = deferred<Response>()
    let signal: AbortSignal | null | undefined
    stubAssistant((_command, init) => {
      signal = init?.signal
      return abortable(init, pending.promise)
    })
    const consoleError = vi.spyOn(console, 'error')
    const { unmount } = render(<AssistantPage />)
    await ask('Xin chào')
    unmount()
    expect(signal?.aborted).toBe(true)
    pending.resolve(echoReply('Xin chào'))
    await new Promise((r) => setTimeout(r, 20))
    expect(consoleError).not.toHaveBeenCalled()
  })

  it('clearing the conversation during a request cancels it; its answer never appears', async () => {
    const pending = deferred<Response>()
    let signal: AbortSignal | null | undefined
    stubAssistant((_command, init) => {
      signal = init?.signal
      return abortable(init, pending.promise)
    })
    render(<AssistantPage />)
    await ask('Xin chào')
    await userEvent.click(screen.getByRole('button', { name: 'Xóa hội thoại' }))
    expect(signal?.aborted).toBe(true)
    pending.resolve(echoReply('Xin chào'))
    await new Promise((r) => setTimeout(r, 20))
    expect(within(log()).queryAllByRole('listitem')).toHaveLength(0)
    expect(screen.queryByTestId('assistant-error')).not.toBeInTheDocument()
    expect(screen.queryByTestId('thinking')).not.toBeInTheDocument()
    expect(send()).toBeDisabled() // empty box, not stuck in "busy"
    await userEvent.type(input(), 'Lại')
    expect(send()).toBeEnabled()
  })
})

describe('AssistantStatus', () => {
  it.each(ASSISTANT_STATES)('shows the $value state', ({ value, label, description }) => {
    render(<AssistantStatus state={value} />)
    expect(screen.getByTestId('assistant-page-state')).toHaveTextContent(label)
    expect(screen.getByText(description)).toBeInTheDocument()
    const chips = screen.getByRole('list', { name: 'Các trạng thái của trợ lý' })
    const current = within(chips)
      .getAllByRole('listitem')
      .filter((li) => li.getAttribute('aria-current') === 'step')
    expect(current).toHaveLength(1)
    expect(current[0]).toHaveTextContent(label)
  })

  it('lists all six pipeline states', () => {
    render(<AssistantStatus state="idle" />)
    const chips = screen.getByRole('list', { name: 'Các trạng thái của trợ lý' })
    expect(within(chips).getAllByRole('listitem').map((li) => li.textContent)).toEqual([
      'Sẵn sàng',
      'Đang nghe',
      'Đang xử lý',
      'Đang nói',
      'Lỗi',
      'Đã dừng',
    ])
  })
})
