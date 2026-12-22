import { cleanup, render } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'
import { Markdown } from './Markdown'

afterEach(cleanup)

const show = (text: string) => render(<Markdown text={text} />).container

it('renders bold, line breaks and lists without markers', () => {
  const box = show('Try **Masala Junction 18** today\nor *later*\n\n* **Dosa** ₹90\n- Idli\n\n1. One\n\n2. Two')
  expect([...box.querySelectorAll('strong')].map((node) => node.textContent)).toEqual(['Masala Junction 18', 'Dosa'])
  expect(box.querySelector('p')?.textContent).toBe('Try Masala Junction 18 today\nor later')
  expect(box.querySelectorAll('ul li')).toHaveLength(2)
  expect(box.querySelectorAll('ol')).toHaveLength(1)
  expect(box.querySelectorAll('ol li')).toHaveLength(2)
  expect(box.textContent).not.toContain('*')
})

it.each(['Try **', 'Try **Masala', 'Try **Masala*', 'Try **Masala**'])('hides markers while streaming: %s', (text) => {
  expect(show(text).textContent).not.toContain('*')
})

it('keeps plain asterisks and never creates markup or links', () => {
  expect(show('2 * 3 * 4').textContent).toBe('2 * 3 * 4')
  const box = show('**<img src=x onerror=alert(1)>** [pay](javascript:alert(1))')
  expect(box.querySelector('img, a, script')).toBeNull()
  expect(box.textContent).toContain('<img src=x onerror=alert(1)>')
})
