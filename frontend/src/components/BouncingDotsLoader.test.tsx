import { act, cleanup, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { LanguageProvider } from '../i18n/LanguageProvider'
import { BouncingDotsLoader } from './BouncingDotsLoader'

beforeEach(() => vi.useFakeTimers())
afterEach(() => {
  cleanup()
  vi.useRealTimers()
})

it('explains a cold start only once the wait is long', () => {
  render(<BouncingDotsLoader />, { wrapper: LanguageProvider })
  expect(screen.getByRole('status', { name: 'Loading' }).textContent).toBe('')
  act(() => vi.advanceTimersByTime(4000))
  expect(screen.queryByText(/Waking up the server/)).toBeNull()
  act(() => vi.advanceTimersByTime(1000))
  expect(screen.getByText(/Waking up the server/)).toBeTruthy()
})
