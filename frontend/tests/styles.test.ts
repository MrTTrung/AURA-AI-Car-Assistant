import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

// jsdom does not apply CSS (vitest `css: false`), so this guards the stylesheet text.
// The real layout is verified in the browser acceptance run (Task 8).
// (`?raw` imports of CSS are empty under `css: false`, so the file is read directly.)
const css = readFileSync(resolve(__dirname, '../src/index.css'), 'utf8')

function mediaBlocks(query: string): string[] {
  const blocks: string[] = []
  let from = 0
  for (;;) {
    const start = css.indexOf(`@media (${query})`, from)
    if (start === -1) return blocks
    let depth = 0
    let i = css.indexOf('{', start)
    const open = i
    for (; i < css.length; i++) {
      if (css[i] === '{') depth++
      else if (css[i] === '}' && --depth === 0) break
    }
    blocks.push(css.slice(open, i + 1))
    from = i
  }
}

describe('responsive stylesheet', () => {
  it('never hides the navigation on narrow screens (only way to switch screens)', () => {
    const narrow = mediaBlocks('max-width: 760px').join('\n')
    expect(narrow).not.toBe('')
    const sidebarRules = [...narrow.matchAll(/\.sidebar\s*\{([^}]*)\}/g)].map((m) => m[1])
    expect(sidebarRules.length).toBeGreaterThan(0)
    for (const rule of sidebarRules) expect(rule).not.toMatch(/display:\s*none/)
  })

  it('keeps the single mobile column from growing wider than the screen', () => {
    const narrow = mediaBlocks('max-width: 760px').join('\n')
    const cockpit = narrow.match(/\.cockpit\s*\{([^}]*)\}/)?.[1] ?? ''
    expect(cockpit).toMatch(/grid-template-columns:\s*minmax\(0,\s*1fr\)/)
  })
})
