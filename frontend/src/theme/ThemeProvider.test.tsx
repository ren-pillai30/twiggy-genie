import { act, cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it } from 'vitest'
import { ThemeToggle } from '../components/ThemeToggle'
import { LanguageProvider } from '../i18n/LanguageProvider'
import { ThemeProvider } from './ThemeProvider'

const root = document.documentElement

beforeEach(() => {
  window.localStorage.clear()
  delete root.dataset['theme']
})
afterEach(cleanup)

function show() {
  render(
    <ThemeProvider>
      <LanguageProvider>
        <ThemeToggle />
      </LanguageProvider>
    </ThemeProvider>,
  )
}

it('switches the whole document and remembers the choice', async () => {
  show()
  expect(root.dataset['theme']).toBe('light')
  await userEvent.click(screen.getByRole('button', { name: 'Switch to dark mode' }))
  expect(root.dataset['theme']).toBe('dark')
  expect(window.localStorage.getItem('twiggy.theme')).toBe('dark')
  await userEvent.click(screen.getByRole('button', { name: 'Switch to light mode' }))
  expect(root.dataset['theme']).toBe('light')
})

it('starts from the theme applied before the app loads', () => {
  root.dataset['theme'] = 'dark'
  show()
  expect(screen.getByRole('button', { name: 'Switch to light mode' })).toBeTruthy()
})

it('follows a change made in another tab', () => {
  show()
  act(() => {
    window.dispatchEvent(new StorageEvent('storage', { key: 'twiggy.theme', newValue: 'dark' }))
  })
  expect(root.dataset['theme']).toBe('dark')
})
