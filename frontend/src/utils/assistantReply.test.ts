import { describe, expect, it } from 'vitest'
import { normalizeCommand, replyWithoutBrain } from './assistantReply'

describe('normalizeCommand', () => {
  it('trims and collapses whitespace', () => {
    expect(normalizeCommand('  a \n\t b  ')).toBe('a b')
    expect(normalizeCommand('   ')).toBe('')
  })
})

describe('replyWithoutBrain', () => {
  it('repeats the command and says nothing was understood or done', () => {
    const reply = replyWithoutBrain('Tìm cây xăng gần nhất')
    expect(reply).toContain('“Tìm cây xăng gần nhất”')
    expect(reply).toContain('AI Brain chưa được tích hợp')
    expect(reply).toContain('chưa thực hiện thao tác nào')
  })

  it('shortens very long commands in the quote', () => {
    const reply = replyWithoutBrain('x'.repeat(300))
    expect(reply).toContain(`“${'x'.repeat(120)}…”`)
    expect(reply).not.toContain('x'.repeat(121))
  })
})
