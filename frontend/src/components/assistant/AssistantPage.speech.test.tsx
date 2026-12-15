import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { stubAssistant } from '../../test/assistant'
import { FakeRecognition, fakeSpeechWindow, lastRecognition } from '../../test/fakeSpeech'
import { AssistantPage, MIC_PRIVACY_NOTICE } from './AssistantPage'

const input = () => screen.getByRole('textbox', { name: 'Câu lệnh cho AURA' })
const log = () => screen.getByRole('log', { name: 'Hội thoại' })
const state = () => screen.getByTestId('assistant-page-state')
const micButton = () => screen.getByRole('button', { name: 'Bật microphone' })

let speechWindow: object

beforeEach(() => {
  speechWindow = fakeSpeechWindow()
  localStorage.clear()
  sessionStorage.clear()
})

/** Open the page, press the mic and accept the privacy notice. */
async function startListening() {
  render(<AssistantPage speechWindow={speechWindow} />)
  await userEvent.click(micButton())
  await userEvent.click(screen.getByRole('button', { name: 'Đồng ý và bật microphone' }))
  return lastRecognition()
}

describe('privacy notice and permission', () => {
  it('never touches the microphone when the page opens', () => {
    render(<AssistantPage speechWindow={speechWindow} />)
    expect(FakeRecognition.instances).toHaveLength(0)
    expect(micButton()).toBeEnabled()
    expect(micButton()).toHaveAccessibleDescription(/kiểm tra, sửa rồi bấm Gửi/)
  })

  it('shows the privacy notice before the first use and starts only after consent', async () => {
    render(<AssistantPage speechWindow={speechWindow} />)
    await userEvent.click(micButton())
    expect(screen.getByText(MIC_PRIVACY_NOTICE)).toBeInTheDocument()
    expect(MIC_PRIVACY_NOTICE).not.toMatch(/google|microsoft|apple/i)
    expect(FakeRecognition.instances).toHaveLength(0)
    expect(screen.getByRole('button', { name: 'Đồng ý và bật microphone' })).toHaveFocus()

    await userEvent.click(screen.getByRole('button', { name: 'Đồng ý và bật microphone' }))
    expect(FakeRecognition.instances).toHaveLength(1)
    expect(lastRecognition().started).toBe(true)
    expect(lastRecognition().lang).toBe('vi-VN')
    expect(screen.queryByText(MIC_PRIVACY_NOTICE)).not.toBeInTheDocument()
  })

  it('declining keeps the microphone off and points to the text box', async () => {
    render(<AssistantPage speechWindow={speechWindow} />)
    await userEvent.click(micButton())
    await userEvent.click(screen.getByRole('button', { name: 'Không, tôi sẽ nhập văn bản' }))
    expect(FakeRecognition.instances).toHaveLength(0)
    expect(screen.getByText(/Microphone chưa được bật/)).toBeInTheDocument()
    expect(input()).toHaveFocus()
  })

  it('asks only once while the screen is open', async () => {
    const rec = await startListening()
    rec.emitStart()
    rec.emitError('no-speech')
    rec.emitEnd()
    await userEvent.click(micButton())
    expect(screen.queryByText(MIC_PRIVACY_NOTICE)).not.toBeInTheDocument()
    expect(FakeRecognition.instances).toHaveLength(2)
  })

  it('explains a denied microphone permission', async () => {
    const rec = await startListening()
    rec.emitError('not-allowed')
    rec.emitEnd()
    expect(screen.getByRole('alert')).toHaveTextContent(/Quyền microphone bị từ chối/)
    expect(state()).toHaveTextContent('Lỗi')
    expect(micButton()).toBeEnabled() // can retry after fixing the permission
  })

  it('explains an insecure page (no microphone outside https/localhost)', () => {
    render(<AssistantPage speechWindow={{ ...speechWindow, isSecureContext: false }} />)
    expect(micButton()).toBeDisabled()
    expect(micButton()).toHaveAccessibleDescription(/https hoặc localhost/)
  })
})

describe('recognition flow', () => {
  it('listens, stops on request and puts the transcript in the input without sending it', async () => {
    const rec = await startListening()
    expect(state()).toHaveTextContent('Sẵn sàng') // permission prompt: microphone not open yet
    rec.emitStart()
    expect(state()).toHaveTextContent('Đang nghe')
    expect(screen.getByTestId('listening-panel')).toHaveTextContent('Đang nghe…')

    rec.emitResult([['nhắc tôi thay', false]])
    expect(screen.getByTestId('interim-transcript')).toHaveTextContent('nhắc tôi thay')

    await userEvent.click(screen.getByRole('button', { name: 'Dừng nghe' }))
    expect(rec.stopped).toBe(true)
    expect(state()).toHaveTextContent('Đang xử lý')

    rec.emitResult([['nhắc tôi thay dầu ngày mai', true]])
    rec.emitEnd()
    expect(state()).toHaveTextContent('Sẵn sàng')
    expect(input()).toHaveValue('nhắc tôi thay dầu ngày mai')
    expect(input()).toHaveFocus()
    expect(screen.getByTestId('recognised-hint')).toBeInTheDocument()
    // Not sent automatically.
    expect(within(log()).queryAllByRole('listitem')).toHaveLength(0)
  })

  it('goes to processing when the browser reports the end of speech', async () => {
    const rec = await startListening()
    rec.emitStart()
    rec.emitSpeechEnd()
    expect(state()).toHaveTextContent('Đang xử lý')
  })

  it('lets the user edit the transcript, then sends only on "Gửi"', async () => {
    const rec = await startListening()
    rec.emitStart()
    rec.emitResult([['bật điều hòa hai mươi hai độ', true]])
    rec.emitEnd()
    await userEvent.clear(input())
    await userEvent.type(input(), 'Bật điều hòa 22 độ')
    const fetchSpy = stubAssistant()
    await userEvent.click(screen.getByRole('button', { name: 'Gửi' }))
    const items = await within(log()).findAllByRole('listitem')
    expect(items[0]).toHaveTextContent('Bật điều hòa 22 độ')
    // Only the edited text is sent, once.
    expect(fetchSpy).toHaveBeenCalledTimes(1)
    expect(JSON.parse(String(fetchSpy.mock.calls[0][1]?.body))).toEqual({ command: 'Bật điều hòa 22 độ' })
  })

  it('appends to text already typed', async () => {
    render(<AssistantPage speechWindow={speechWindow} />)
    await userEvent.type(input(), 'Tìm')
    await userEvent.click(micButton())
    await userEvent.click(screen.getByRole('button', { name: 'Đồng ý và bật microphone' }))
    const rec = lastRecognition()
    rec.emitStart()
    rec.emitResult([['cây xăng', true]])
    rec.emitEnd()
    expect(input()).toHaveValue('Tìm cây xăng')
  })

  it('reports an empty transcript instead of filling the input', async () => {
    const rec = await startListening()
    rec.emitStart()
    rec.emitResult([['   ', true]])
    rec.emitEnd()
    expect(screen.getByRole('alert')).toHaveTextContent(/Không nhận dạng được nội dung/)
    expect(state()).toHaveTextContent('Lỗi')
    expect(input()).toHaveValue('')
  })

  it.each([
    ['no-speech', /Không nghe thấy giọng nói/],
    ['network', /Không kết nối được dịch vụ nhận dạng/],
    ['audio-capture', /Không tìm thấy microphone/],
    ['language-not-supported', /không hỗ trợ nhận dạng tiếng Việt/],
  ])('shows the %s error', async (code, message) => {
    const rec = await startListening()
    rec.emitStart()
    rec.emitError(code)
    rec.emitEnd()
    expect(screen.getByRole('alert')).toHaveTextContent(message)
    expect(state()).toHaveTextContent('Lỗi')
    expect(input()).toHaveValue('')
  })

  it('cancel discards the result and shows "interrupted" without an error', async () => {
    const rec = await startListening()
    rec.emitStart()
    rec.emitResult([['xóa hết', false]])
    await userEvent.click(screen.getByRole('button', { name: 'Hủy nghe' }))
    expect(rec.aborted).toBe(true)
    rec.emitError('aborted')
    rec.emitEnd()
    expect(state()).toHaveTextContent('Đã dừng')
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(input()).toHaveValue('')
  })

  it('an abort by the browser is reported as interrupted', async () => {
    const rec = await startListening()
    rec.emitStart()
    rec.emitError('aborted')
    rec.emitEnd()
    expect(state()).toHaveTextContent('Đã dừng')
    expect(screen.getByRole('alert')).toHaveTextContent(/bị dừng giữa chừng/)
  })

  it('reports a browser that refuses to start', async () => {
    FakeRecognition.failOnStart = true
    await startListening()
    expect(screen.getByRole('alert')).toHaveTextContent(/Không bật được nhận dạng giọng nói/)
    expect(state()).toHaveTextContent('Lỗi')
  })

  it('sending text clears a previous recognition error', async () => {
    const rec = await startListening()
    rec.emitError('network')
    rec.emitEnd()
    stubAssistant()
    await userEvent.type(input(), 'Xin chào{Enter}')
    await within(log()).findByText('AURA trả lời: “Xin chào”')
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(state()).toHaveTextContent('Sẵn sàng')
  })

  it('releases the microphone when leaving the page', async () => {
    const { unmount } = render(<AssistantPage speechWindow={speechWindow} />)
    await userEvent.click(micButton())
    await userEvent.click(screen.getByRole('button', { name: 'Đồng ý và bật microphone' }))
    const rec = lastRecognition()
    rec.emitStart()
    expect(rec.aborted).toBe(false)
    unmount()
    expect(rec.aborted).toBe(true)
    rec.emitEnd() // a late browser event after unmount must not throw
  })

  it('stores nothing; recognition itself calls no backend', async () => {
    const setItem = vi.spyOn(Storage.prototype, 'setItem')
    const fetchSpy = stubAssistant()
    const rec = await startListening()
    rec.emitStart()
    rec.emitResult([['tìm trạm sạc', true]])
    rec.emitEnd()
    expect(fetchSpy).not.toHaveBeenCalled() // nothing leaves before Gửi
    await userEvent.click(screen.getByRole('button', { name: 'Gửi' }))
    await within(log()).findByText('AURA trả lời: “tìm trạm sạc”')
    expect(setItem).not.toHaveBeenCalled()
    expect(localStorage.length + sessionStorage.length).toBe(0)
    expect(fetchSpy).toHaveBeenCalledTimes(1) // only the local assistant endpoint
  })
})
