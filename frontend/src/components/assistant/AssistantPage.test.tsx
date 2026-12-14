import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ASSISTANT_STATES, MAX_COMMAND_LENGTH } from '../../types/assistant'
import { AssistantPage } from './AssistantPage'
import { AssistantStatus } from './AssistantStatus'

const input = () => screen.getByRole('textbox', { name: 'Câu lệnh cho AURA' })
const send = () => screen.getByRole('button', { name: 'Gửi' })
const log = () => screen.getByRole('log', { name: 'Hội thoại' })

afterEach(() => {
  vi.restoreAllMocks()
  localStorage.clear()
})

describe('AssistantPage', () => {
  it('states plainly that the AI Brain is not integrated', () => {
    render(<AssistantPage />)
    expect(screen.getByRole('heading', { name: 'Trợ lý AURA' })).toBeInTheDocument()
    expect(screen.getByTestId('brain-notice')).toHaveTextContent('AI Brain chưa được tích hợp')
    expect(screen.getByTestId('brain-notice')).toHaveTextContent('không được lưu')
    expect(within(log()).getByText(/Chưa có hội thoại/)).toBeInTheDocument()
  })

  it('starts idle', () => {
    render(<AssistantPage />)
    expect(screen.getByTestId('assistant-page-state')).toHaveTextContent('Sẵn sàng')
    const chips = screen.getByRole('list', { name: 'Các trạng thái của trợ lý' })
    expect(within(chips).getByText('Sẵn sàng')).toHaveAttribute('aria-current', 'step')
  })

  it('disables the microphone and points to the text box when the browser has no speech API', () => {
    render(<AssistantPage />) // jsdom: no SpeechRecognition
    const mic = screen.getByRole('button', { name: 'Bật microphone' })
    expect(mic).toBeDisabled()
    expect(mic).toHaveAccessibleDescription(/không hỗ trợ nhận dạng giọng nói.*ô văn bản/)
  })

  it('sends typed text and answers honestly without claiming to understand', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch')
    render(<AssistantPage />)
    await userEvent.type(input(), '  Bật   điều hòa 22 độ  ')
    await userEvent.click(send())

    const items = within(log()).getAllByRole('listitem')
    expect(items).toHaveLength(2)
    expect(items[0]).toHaveTextContent('Bạn')
    expect(items[0]).toHaveTextContent('Bật điều hòa 22 độ') // whitespace normalised
    expect(items[1]).toHaveTextContent('AURA')
    expect(items[1]).toHaveTextContent('Mình đã nhận: “Bật điều hòa 22 độ”')
    expect(items[1]).toHaveTextContent('chưa hiểu được lệnh này')
    expect(items[1]).toHaveTextContent('chưa thực hiện thao tác nào')
    expect(items[1]).not.toHaveTextContent(/đã bật|thành công/i)

    expect(input()).toHaveValue('')
    expect(screen.getByTestId('assistant-page-state')).toHaveTextContent('Sẵn sàng')
    // Nothing leaves the page: no backend call, nothing persisted.
    expect(fetchSpy).not.toHaveBeenCalled()
    expect(localStorage.length).toBe(0)
  })

  it('submits with Enter and keeps the conversation in order', async () => {
    render(<AssistantPage />)
    await userEvent.type(input(), 'Câu một{Enter}')
    await userEvent.type(input(), 'Câu hai{Enter}')
    const users = within(log())
      .getAllByRole('listitem')
      .filter((li) => li.classList.contains('msg-user'))
    expect(users.map((li) => li.querySelector('p')?.textContent)).toEqual(['Câu một', 'Câu hai'])
  })

  it('does not send empty or whitespace-only text', async () => {
    render(<AssistantPage />)
    expect(send()).toBeDisabled()
    await userEvent.type(input(), '    ')
    expect(send()).toBeDisabled()
    await userEvent.type(input(), '{Enter}')
    expect(within(log()).queryAllByRole('listitem')).toHaveLength(0)
  })

  it('limits the command length', () => {
    render(<AssistantPage />)
    expect(input()).toHaveAttribute('maxLength', String(MAX_COMMAND_LENGTH))
  })

  it('renders user text as text, not HTML', async () => {
    render(<AssistantPage />)
    await userEvent.type(input(), '<img src=x onerror=alert(1)>{Enter}')
    expect(log().querySelector('img')).toBeNull()
    expect(within(log()).getAllByText(/<img src=x/).length).toBeGreaterThan(0)
  })

  it('clears the conversation', async () => {
    render(<AssistantPage />)
    const clear = screen.getByRole('button', { name: 'Xóa hội thoại' })
    expect(clear).toBeDisabled()
    await userEvent.type(input(), 'Xin chào{Enter}')
    await userEvent.click(clear)
    expect(within(log()).queryAllByRole('listitem')).toHaveLength(0)
    expect(within(log()).getByText(/Chưa có hội thoại/)).toBeInTheDocument()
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
