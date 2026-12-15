import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { stubAssistant } from '../../test/assistant'
import { fakeSpeechWindow, lastRecognition } from '../../test/fakeSpeech'
import { EN_LOCAL, VI_LOCAL, VI_ONLINE, fakeSynthesisWindow } from '../../test/fakeSynthesis'
import { AssistantPage, NO_LOCAL_VOICE_NOTICE } from './AssistantPage'

const input = () => screen.getByRole('textbox', { name: 'Câu lệnh cho AURA' })
const state = () => screen.getByTestId('assistant-page-state')
const readButtons = () => screen.queryAllByRole('button', { name: 'Đọc câu trả lời' })
const ttsInfo = () => screen.getByTestId('tts-info')

beforeEach(() => {
  localStorage.clear()
  sessionStorage.clear()
  stubAssistant() // the backend answers every command (fake, see test/assistant.ts)
})

/** Page with fake speech recognition + fake synthesis exposing `voices`. */
function setup(voices = [EN_LOCAL, VI_ONLINE, VI_LOCAL]) {
  const { win, synth } = fakeSynthesisWindow(voices)
  const speechWindow = { ...fakeSpeechWindow(), ...win }
  const view = render(<AssistantPage speechWindow={speechWindow} />)
  return { synth, ...view }
}

/** Send a command and wait for AURA's answer. */
async function send(text: string) {
  const before = document.querySelectorAll('.msg-aura').length
  await userEvent.type(input(), `${text}{Enter}`)
  await waitFor(() => expect(document.querySelectorAll('.msg-aura')).toHaveLength(before + 1))
}

describe('voice availability', () => {
  it('without speechSynthesis: answers stay text only', async () => {
    render(<AssistantPage />) // jsdom: no speechSynthesis
    expect(ttsInfo()).toHaveTextContent('không hỗ trợ đọc câu trả lời')
    await send('Xin chào')
    expect(readButtons()[0]).toBeDisabled()
  })

  it('with a local Vietnamese voice: shows it and enables reading', async () => {
    setup()
    expect(ttsInfo()).toHaveTextContent('Giọng đọc cục bộ: Microsoft An - Vietnamese (Vietnam)')
    await send('Xin chào')
    expect(readButtons()[0]).toBeEnabled()
  })

  it.each([
    ['no Vietnamese voice at all', [EN_LOCAL]],
    ['only a cloud Vietnamese voice', [EN_LOCAL, VI_ONLINE]],
  ])('%s: explains, guides the install, never speaks', async (_name, voices) => {
    const { synth } = setup(voices)
    expect(ttsInfo()).toHaveTextContent(NO_LOCAL_VOICE_NOTICE)
    expect(ttsInfo()).toHaveTextContent(/Time & language.*Speech/)
    expect(ttsInfo()).toHaveTextContent(/Add voices.*Vietnamese/)
    await send('Xin chào')
    expect(readButtons()[0]).toBeDisabled()
    await userEvent.click(readButtons()[0])
    expect(synth.spoken).toHaveLength(0)
  })

  it('waits for the voice list, then follows voiceschanged', async () => {
    const { synth } = setup([])
    expect(ttsInfo()).toHaveTextContent('Đang chờ trình duyệt cung cấp danh sách giọng đọc')
    synth.setVoices([EN_LOCAL, VI_LOCAL])
    expect(ttsInfo()).toHaveTextContent('Giọng đọc cục bộ: Microsoft An')
  })

  it('"Tải lại danh sách giọng đọc" picks up a voice installed afterwards', async () => {
    const { synth } = setup([EN_LOCAL])
    synth.voices = [EN_LOCAL, VI_LOCAL] // installed; this browser fires no event
    await userEvent.click(screen.getByRole('button', { name: 'Tải lại danh sách giọng đọc' }))
    expect(ttsInfo()).toHaveTextContent('Giọng đọc cục bộ: Microsoft An')
  })
})

describe('reading answers', () => {
  it('never reads on its own: not when opening the page, not after an answer', async () => {
    const { synth } = setup()
    await send('Bật điều hòa')
    expect(synth.spoken).toHaveLength(0)
    expect(readButtons()).toHaveLength(1) // one per AURA answer, none on the user's message
  })

  it('reads with the local Vietnamese voice and shows the speaking state', async () => {
    const { synth } = setup()
    await send('Bật điều hòa')
    await userEvent.click(readButtons()[0])
    expect(synth.spoken).toHaveLength(1)
    expect(synth.spoken[0].voice).toBe(VI_LOCAL)
    expect(synth.spoken[0].text).toBe('AURA trả lời: “Bật điều hòa”') // the backend reply, as received
    expect(screen.getByTestId('speaking-label')).toHaveTextContent('Đang chuẩn bị đọc')

    synth.emitStart()
    expect(screen.getByTestId('speaking-label')).toHaveTextContent('Đang đọc')
    expect(state()).toHaveTextContent('Đang nói')

    synth.emitEnd()
    expect(screen.queryByTestId('speaking-label')).not.toBeInTheDocument()
    expect(readButtons()).toHaveLength(1)
    expect(state()).toHaveTextContent('Sẵn sàng')
  })

  it('"Dừng đọc" stops reading', async () => {
    const { synth } = setup()
    await send('Một')
    await userEvent.click(readButtons()[0])
    synth.emitStart()
    const cancels = synth.cancelCount
    await userEvent.click(screen.getByRole('button', { name: 'Dừng đọc' }))
    expect(synth.cancelCount).toBe(cancels + 1)
    expect(screen.queryByTestId('speaking-label')).not.toBeInTheDocument()
    expect(state()).toHaveTextContent('Sẵn sàng')
  })

  it('a new question stops the answer being read', async () => {
    const { synth } = setup()
    await send('Một')
    await userEvent.click(readButtons()[0])
    synth.emitStart()
    const cancels = synth.cancelCount
    await send('Hai')
    expect(synth.cancelCount).toBeGreaterThan(cancels)
    expect(screen.queryByTestId('speaking-label')).not.toBeInTheDocument()
    expect(synth.spoken).toHaveLength(1) // the new answer is not read automatically
  })

  it('pressing the microphone stops reading', async () => {
    const { synth } = setup()
    await send('Một')
    await userEvent.click(readButtons()[0])
    synth.emitStart()
    const cancels = synth.cancelCount
    await userEvent.click(screen.getByRole('button', { name: 'Bật microphone' }))
    expect(synth.cancelCount).toBeGreaterThan(cancels)
    expect(screen.queryByTestId('speaking-label')).not.toBeInTheDocument()
    // Module 2 flow unchanged: privacy notice, then listening.
    await userEvent.click(screen.getByRole('button', { name: 'Đồng ý và bật microphone' }))
    lastRecognition().emitStart()
    expect(state()).toHaveTextContent('Đang nghe')
  })

  it('leaving the page stops reading', async () => {
    const { synth, unmount } = setup()
    await send('Một')
    await userEvent.click(readButtons()[0])
    synth.emitStart()
    const cancels = synth.cancelCount
    unmount()
    expect(synth.cancelCount).toBe(cancels + 1)
  })

  it('never reads two answers at once', async () => {
    const { synth } = setup()
    await send('Một')
    await send('Hai')
    const [first, second] = readButtons()
    await userEvent.click(first)
    synth.emitStart()
    const firstUtterance = synth.current
    await userEvent.click(second)
    expect(synth.current?.text).toMatch(/“Hai”/)
    expect(screen.getAllByRole('button', { name: 'Dừng đọc' })).toHaveLength(1)
    const log = within(screen.getByRole('log'))
    const auraItems = log.getAllByRole('listitem').filter((li) => li.classList.contains('msg-aura'))
    expect(within(auraItems[1]).getByRole('button', { name: 'Dừng đọc' })).toBeInTheDocument()
    // A late event from the first utterance does not disturb the second.
    synth.emitEnd(firstUtterance)
    expect(within(auraItems[1]).getByRole('button', { name: 'Dừng đọc' })).toBeInTheDocument()
  })

  it('shows speech synthesis errors', async () => {
    const { synth } = setup()
    await send('Một')
    await userEvent.click(readButtons()[0])
    synth.emitStart()
    synth.emitError('audio-hardware')
    expect(screen.getByTestId('tts-error')).toHaveTextContent('kiểm tra loa hoặc tai nghe')
    expect(state()).toHaveTextContent('Lỗi')
    expect(readButtons()[0]).toBeEnabled() // can try again
    // Stopping or reading again clears the error.
    await userEvent.click(readButtons()[0])
    expect(screen.queryByTestId('tts-error')).not.toBeInTheDocument()
  })

  it('an engine that refuses to speak is reported', async () => {
    const { synth } = setup()
    synth.failOnSpeak = true
    await send('Một')
    await userEvent.click(readButtons()[0])
    expect(screen.getByTestId('tts-error')).toHaveTextContent('Không bắt đầu đọc được')
    expect(screen.queryByTestId('speaking-label')).not.toBeInTheDocument()
  })

  it('an interruption by the browser ends quietly', async () => {
    const { synth } = setup()
    await send('Một')
    await userEvent.click(readButtons()[0])
    synth.emitStart()
    synth.emitError('interrupted')
    expect(screen.queryByTestId('tts-error')).not.toBeInTheDocument()
    expect(state()).toHaveTextContent('Sẵn sàng')
  })

  it('reading sends nothing anywhere and stores nothing', async () => {
    const fetchSpy = stubAssistant()
    const setItem = vi.spyOn(Storage.prototype, 'setItem')
    const { synth } = setup()
    await send('Một')
    await userEvent.click(readButtons()[0])
    synth.emitStart()
    synth.emitEnd()
    expect(fetchSpy).toHaveBeenCalledTimes(1) // only the question itself, to the local backend
    expect(setItem).not.toHaveBeenCalled()
    expect(localStorage.length + sessionStorage.length).toBe(0)
  })
})
