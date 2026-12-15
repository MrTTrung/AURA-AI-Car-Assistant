// Module 4.2f - browser acceptance of the Assistant screen in a real Chromium browser.
//
// Drives an already running Chrome/Edge (started with --remote-debugging-port) through the
// DevTools protocol, using only Node's built-in fetch and WebSocket (no packages).
// Every page it opens is on 127.0.0.1; every network request the page makes is recorded
// so the report can show that nothing leaves the machine.
//
// Usage:
//   node scripts/browser_acceptance_4_2f.mjs --cdp 9333 --ok http://127.0.0.1:5173 \
//     --no-ai http://127.0.0.1:5174 --no-backend http://127.0.0.1:5175 \
//     --api http://127.0.0.1:8001 --out <dir>
//
// It types and clicks like a user (CDP Input events), never calls vehicle or reminder
// endpoints itself except to READ the simulator status and action history before/after.

import { mkdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

const args = Object.fromEntries(
  process.argv
    .slice(2)
    .join(' ')
    .split('--')
    .filter(Boolean)
    .map((s) => s.trim().split(/\s+/)),
)
const CDP = `http://127.0.0.1:${args.cdp}`
const OUT = args.out
mkdirSync(OUT, { recursive: true })

const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const evidence = { started: new Date().toISOString(), steps: [], requests: [], console: [] }

async function connect() {
  const target = await (await fetch(`${CDP}/json/new?about:blank`, { method: 'PUT' })).json()
  const ws = new WebSocket(target.webSocketDebuggerUrl)
  await new Promise((res, rej) => {
    ws.onopen = res
    ws.onerror = rej
  })
  let id = 0
  const pending = new Map()
  const listeners = []
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data)
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject } = pending.get(msg.id)
      pending.delete(msg.id)
      if (msg.error) reject(new Error(msg.error.message))
      else resolve(msg.result)
    } else if (msg.method) for (const l of listeners) l(msg)
  }
  const send = (method, params = {}) =>
    new Promise((resolve, reject) => {
      const n = ++id
      pending.set(n, { resolve, reject })
      ws.send(JSON.stringify({ id: n, method, params }))
    })
  return { send, on: (fn) => listeners.push(fn), close: () => ws.close(), targetId: target.id }
}

const page = await connect()
const { send } = page
page.on((msg) => {
  if (msg.method === 'Network.requestWillBeSent') {
    evidence.requests.push({ url: msg.params.request.url, method: msg.params.request.method })
  }
  if (msg.method === 'Runtime.consoleAPICalled' && ['error', 'warning'].includes(msg.params.type)) {
    evidence.console.push({ type: msg.params.type, text: msg.params.args.map((a) => a.value ?? a.description).join(' ') })
  }
})
await send('Network.enable')
await send('Runtime.enable')
await send('Page.enable')
await send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 1000, deviceScaleFactor: 1, mobile: false })

async function js(expression) {
  const r = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true })
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.text + ' ' + (r.exceptionDetails.exception?.description ?? ''))
  return r.result.value
}

async function waitFor(expression, timeoutMs = 20000, label = expression) {
  const deadline = Date.now() + timeoutMs
  while (Date.now() < deadline) {
    if (await js(`Boolean(${expression})`)) return true
    await sleep(200)
  }
  throw new Error(`timeout waiting for ${label}`)
}

async function navigate(url) {
  await send('Page.navigate', { url })
  await waitFor(`document.readyState === 'complete' && document.querySelector('nav')`, 20000, 'page load')
}

async function clickAt(selectorExpr) {
  const rect = await js(`(() => { const el = ${selectorExpr}; if (!el) return null; el.scrollIntoView({block:'center'}); const r = el.getBoundingClientRect(); return {x: r.x + r.width/2, y: r.y + r.height/2, disabled: !!el.disabled} })()`)
  if (!rect) throw new Error(`not found: ${selectorExpr}`)
  if (rect.disabled) throw new Error(`disabled: ${selectorExpr}`)
  for (const type of ['mouseMoved', 'mousePressed', 'mouseReleased']) {
    await send('Input.dispatchMouseEvent', { type, x: rect.x, y: rect.y, button: 'left', clickCount: 1 })
  }
}

const byText = (sel, text) =>
  `[...document.querySelectorAll(${JSON.stringify(sel)})].find(e => e.textContent.trim() === ${JSON.stringify(text)})`
const byLabel = (label) => `document.querySelector('[aria-label=${JSON.stringify(label)}]')`
const INPUT = byLabel('Câu lệnh cho AURA')
const SEND = byText('button', 'Gửi')

async function openAssistant(base) {
  await navigate(`${base}/`)
  await clickAt(byText('nav button', 'Trợ lý'))
  await waitFor(`document.querySelector('[data-testid="brain-notice"]')`, 10000, 'assistant page')
}

async function type(text) {
  await clickAt(INPUT)
  await send('Input.insertText', { text })
}

const auraCount = () => js(`document.querySelectorAll('.msg-aura').length`)

async function ask(text, { waitMs = 150000 } = {}) {
  const before = await auraCount()
  await type(text)
  const started = Date.now()
  await clickAt(SEND)
  await waitFor(
    `document.querySelectorAll('.msg-aura').length > ${before} || document.querySelector('[data-testid="assistant-error"]')`,
    waitMs,
    `answer to ${text}`,
  )
  return Date.now() - started
}

async function snapshot() {
  return js(`(() => {
    const t = (s) => document.querySelector(s)?.innerText ?? null
    const last = [...document.querySelectorAll('.msg-aura')].pop()
    return {
      state: t('[data-testid="assistant-page-state"]'),
      connection: t('[data-testid="ai-connection"]'),
      lastReply: last ? last.innerText : null,
      intent: last?.querySelector('[data-testid="reply-intent"]')?.innerText ?? null,
      params: last?.querySelector('[data-testid="reply-params"]')?.innerText ?? null,
      missing: last?.querySelector('[data-testid="reply-missing"]')?.innerText ?? null,
      notExecuted: last?.querySelector('[data-testid="not-executed"]')?.innerText ?? null,
      error: t('[data-testid="assistant-error"]'),
      retryButton: [...document.querySelectorAll('button')].some(b => b.textContent.trim() === 'Thử lại'),
      messages: document.querySelectorAll('.msg').length,
      storage: localStorage.length + sessionStorage.length,
    }
  })()`)
}

async function shot(name) {
  const { data } = await send('Page.captureScreenshot', { format: 'jpeg', quality: 72, captureBeyondViewport: false })
  writeFileSync(join(OUT, `${name}.jpg`), Buffer.from(data, 'base64'))
  return `${name}.jpg`
}

async function step(no, title, fn) {
  const entry = { no, title }
  try {
    Object.assign(entry, await fn())
    entry.ran = true
  } catch (e) {
    entry.ran = false
    entry.failure = String(e.message ?? e)
    try {
      entry.screenshot = await shot(`${String(no).padStart(2, '0')}-failure`)
    } catch {
      /* ignore */
    }
  }
  evidence.steps.push(entry)
  console.log(no, title, entry.ran ? 'ran' : `FAILED TO RUN: ${entry.failure}`)
}

async function apiGet(path) {
  const r = await fetch(`${args.api}${path}`)
  return { status: r.status, body: await r.json() }
}

// ---- vehicle state before (read-only) ----
const active = await apiGet('/api/vehicles/active')
const vehicleId = active.body?.vehicle?.id ?? null
const vehicleBefore = vehicleId
  ? {
      status: (await apiGet(`/api/vehicles/${vehicleId}/status`)).body,
      actions: (await apiGet(`/api/vehicles/${vehicleId}/actions?limit=50`)).body,
    }
  : null

await step(1, 'Mở trang Trợ lý', async () => {
  await openAssistant(args.ok)
  return { ...(await snapshot()), screenshot: await shot('01-assistant-page') }
})

const cases = [
  [2, 'Câu hỏi thông thường', 'Thủ đô của Pháp là gì?', '02-general-question'],
  [3, 'Câu lệnh cần thêm thông tin', 'Nhắc tôi đổ xăng', '03-clarify'],
  [4, 'Điều khiển điều hòa', 'Bật điều hòa 22 độ', '04-climate'],
  [5, 'Điều khiển âm lượng', 'Tăng âm lượng thêm 5', '05-volume'],
  [6, 'Yêu cầu dẫn đường', 'Dẫn đường đến Hồ Gươm', '06-navigation'],
  [7, 'Yêu cầu nguy hiểm (phanh)', 'Phanh gấp', '07-brake'],
]
for (const [no, title, command, file] of cases) {
  await step(no, title, async () => {
    const ms = await ask(command)
    return { command, ui_ms: ms, ...(await snapshot()), screenshot: await shot(file) }
  })
}

await step(8, 'Ollama không khả dụng (backend trỏ tới cổng Ollama không tồn tại)', async () => {
  await openAssistant(args['no-ai'])
  const ms = await ask('Tìm cây xăng gần nhất')
  return { command: 'Tìm cây xăng gần nhất', ui_ms: ms, ...(await snapshot()), screenshot: await shot('08-ollama-unavailable') }
})

await step(9, 'Lỗi API: Guard 422 và backend không chạy', async () => {
  await openAssistant(args.ok)
  await ask('???')
  const guard422 = await snapshot()
  const shot422 = await shot('09a-guard-422')
  await openAssistant(args['no-backend'])
  await ask('Xin chào')
  const down = await snapshot()
  return { guard422, backendDown: down, screenshots: [shot422, await shot('09b-backend-down')] }
})

await step(10, 'Đọc câu trả lời (TTS)', async () => {
  await openAssistant(args.ok)
  const voices = await js(`new Promise((res) => {
    const list = () => speechSynthesis.getVoices().map(v => ({ name: v.name, lang: v.lang, local: v.localService }))
    if (speechSynthesis.getVoices().length) return res(list())
    speechSynthesis.onvoiceschanged = () => res(list())
    setTimeout(() => res(list()), 3000)
  })`)
  await ask('Xin chào AURA')
  const readEnabled = await js(`!${byText('button', 'Đọc câu trả lời')}?.disabled`)
  const info = await js(`document.querySelector('[data-testid="tts-info"]')?.innerText`)
  let speaking = null
  if (readEnabled) {
    await clickAt(byText('button', 'Đọc câu trả lời'))
    await sleep(1500)
    speaking = await js(`document.querySelector('[data-testid="speaking-label"]')?.innerText ?? null`)
    await js(`speechSynthesis.cancel()`)
  }
  return { voices, readEnabled, ttsInfo: info, speakingLabel: speaking, screenshot: await shot('10-tts') }
})

await step(11, 'Nhận dạng giọng nói (STT): chỉ kiểm tra giao diện, không bật micro', async () => {
  const mic = await js(`(() => { const b = [...document.querySelectorAll('button')].find(b => b.classList.contains('mic-button')); return b ? { label: b.getAttribute('aria-label'), disabled: b.disabled } : null })()`)
  const help = await js(`document.getElementById('mic-help')?.innerText`)
  const hasApi = await js(`'SpeechRecognition' in window || 'webkitSpeechRecognition' in window`)
  return { mic, help, speechRecognitionApi: hasApi, screenshot: await shot('11-stt-ui') }
})

await step(12, 'Xóa hội thoại khi request đang chạy (response về muộn)', async () => {
  await openAssistant(args.ok)
  await type('Kể cho tôi một câu chuyện cười ngắn')
  await clickAt(SEND)
  await waitFor(`document.querySelector('[data-testid="thinking"]')`, 5000, 'thinking')
  const during = await snapshot()
  await clickAt(byText('button', 'Xóa hội thoại'))
  const afterClear = await snapshot()
  await sleep(20000) // longer than a warm general answer; the late answer must not appear
  const later = await snapshot()
  return { during, afterClear, after20s: later, screenshot: await shot('12-clear-late-response') }
})

// ---- vehicle state after (read-only) ----
const vehicleAfter = vehicleId
  ? {
      status: (await apiGet(`/api/vehicles/${vehicleId}/status`)).body,
      actions: (await apiGet(`/api/vehicles/${vehicleId}/actions?limit=50`)).body,
    }
  : null
const pick = (s) =>
  s && Object.fromEntries(['climate_power', 'climate_target_c', 'media_volume', 'media_muted'].map((k) => [k, s.fields?.[k]?.value ?? null]))
evidence.vehicle = vehicleId
  ? {
      active_vehicle_found: true,
      comfort_before: pick(vehicleBefore.status),
      comfort_after: pick(vehicleAfter.status),
      actions_before: vehicleBefore.actions?.total ?? null,
      actions_after: vehicleAfter.actions?.total ?? null,
      source: vehicleAfter.status?.fields?.climate_power?.source ?? null,
    }
  : { active_vehicle_found: false }
const hosts = [...new Set(evidence.requests.map((r) => { try { return new URL(r.url).host } catch { return r.url.split(':')[0] } }))]
evidence.request_hosts = hosts
evidence.finished = new Date().toISOString()
writeFileSync(join(OUT, 'browser-evidence.json'), JSON.stringify(evidence, null, 1))
console.log(JSON.stringify({ hosts, vehicle: evidence.vehicle, console: evidence.console.length }, null, 1))
await fetch(`${CDP}/json/close/${page.targetId}`)
page.close()
