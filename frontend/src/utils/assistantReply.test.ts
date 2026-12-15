import { describe, expect, it } from 'vitest'
import { assistantResponse } from '../test/assistant'
import { ASSISTANT_INTENTS } from '../types/assistant'
import {
  INTENT_LABELS,
  formatParamValue,
  isActionIntent,
  normalizeCommand,
  paramLabel,
  parseAssistantResponse,
} from './assistantReply'

describe('normalizeCommand', () => {
  it('trims and collapses whitespace', () => {
    expect(normalizeCommand('  a \n\t b  ')).toBe('a b')
    expect(normalizeCommand('   ')).toBe('')
  })
})

describe('parseAssistantResponse', () => {
  it('accepts a body matching the backend contract', () => {
    const body = assistantResponse({
      kind: 'NOT_EXECUTED',
      intent: 'SET_CLIMATE',
      params: { power: true, temperature_c: 22.5 },
    })
    expect(parseAssistantResponse(body)).toEqual(body)
  })

  it('accepts every reply kind the backend sends with 200, and a refusal category', () => {
    for (const kind of ['ANSWER', 'CLARIFY', 'NOT_EXECUTED', 'NOT_UNDERSTOOD', 'UNSUPPORTED'] as const) {
      expect(parseAssistantResponse(assistantResponse({ kind }))).not.toBeNull()
    }
    const refusal = assistantResponse({ kind: 'UNSUPPORTED', intent: null, control_category: 'STEERING' })
    expect(parseAssistantResponse(refusal)).toEqual(refusal)
  })

  it.each([
    ['executed true', { executed: true }],
    ['executed missing', { executed: undefined }],
    ['executed as string', { executed: 'false' }],
    ['INVALID_INPUT kind (sent as 422, never 200)', { kind: 'INVALID_INPUT' }],
    ['unknown kind', { kind: 'DONE' }],
    ['empty reply', { reply: '   ' }],
    ['reply not a string', { reply: 42 }],
    ['very long reply', { reply: 'x'.repeat(4001) }],
    ['unknown language', { language: 'fr' }],
    ['unknown intent', { intent: 'OPEN_DOOR' }],
    ['unknown control category', { control_category: 'HORN' }],
    ['params not an object', { params: [] }],
    ['nested param value', { params: { a: { b: 1 } } }],
    ['null param value', { params: { a: null } }],
    ['infinite number', { params: { a: Number.POSITIVE_INFINITY } }],
    ['too many params', { params: Object.fromEntries(Array.from({ length: 11 }, (_, i) => [`p${i}`, i])) }],
    ['missing not a list', { missing: 'when' }],
    ['missing with a non-string', { missing: [1] }],
  ])('rejects %s', (_name, change) => {
    expect(parseAssistantResponse({ ...assistantResponse(), ...change })).toBeNull()
  })

  it('rejects non-objects', () => {
    for (const body of [null, undefined, 'text', 1, [], true]) expect(parseAssistantResponse(body)).toBeNull()
  })
})

describe('labels', () => {
  it('has a Vietnamese label for every intent', () => {
    for (const intent of ASSISTANT_INTENTS) expect(INTENT_LABELS[intent]).toMatch(/\S/)
  })

  it('labels parameters and "one of" groups, and falls back to the raw name', () => {
    expect(paramLabel('when')).toBe('thời gian')
    expect(paramLabel('climate_setting')).toBe('bật/tắt hoặc nhiệt độ')
    expect(paramLabel('something_new')).toBe('something_new')
    expect(paramLabel('toString')).toBe('toString') // not taken from Object.prototype
  })

  it('formats values', () => {
    expect(formatParamValue(true)).toBe('có')
    expect(formatParamValue(false)).toBe('không')
    expect(formatParamValue(22.5)).toBe('22.5')
    expect(formatParamValue('Hồ Gươm')).toBe('Hồ Gươm')
  })

  it('knows which intents would change something', () => {
    expect(isActionIntent('SET_CLIMATE')).toBe(true)
    expect(isActionIntent('START_NAVIGATION')).toBe(true)
    expect(isActionIntent('GENERAL_QUESTION')).toBe(false)
    expect(isActionIntent(null)).toBe(false)
  })
})
