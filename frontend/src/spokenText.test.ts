import { expect, it } from 'vitest'
import { spokenSentences } from './spokenText'

it('speaks plain text without markdown, links or emoji', () => {
  const reply = [
    '## Picks 🍛',
    '- **Masala Dosa** at _Kitchen_, `₹180`',
    '* See [the menu](https://example.com/menu)',
    '> Join: https://example.com/g/abc',
    '---',
  ].join('\n')
  expect(spokenSentences(reply)).toEqual(['Picks', 'Masala Dosa at Kitchen, ₹180', 'See the menu', 'Join:'])
})

it('splits long sentences at natural breaks without losing words', () => {
  const clauses = Array.from({ length: 12 }, (_, index) => `dish number ${index} with extra chutney`).join(', ')
  for (const long of [clauses, clauses.replaceAll(',', '')]) {
    const parts = spokenSentences(long)
    expect(parts.length).toBeGreaterThan(1)
    expect(Math.max(...parts.map((part) => part.length))).toBeLessThanOrEqual(200)
    expect(parts.join(' ')).toBe(long)
  }
  expect(spokenSentences('x'.repeat(450)).map((part) => part.length)).toEqual([200, 200, 50])
})
