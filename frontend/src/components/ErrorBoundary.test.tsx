import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ErrorBoundary } from './ErrorBoundary'

beforeEach(() => {
  window.localStorage.clear()
  vi.spyOn(console, 'error').mockImplementation(() => undefined)
})

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

function Crash(): never {
  throw new Error('secret internals')
}

it('replaces a crashed app with a recovery button and hides the error', async () => {
  const reload = vi.fn()
  render(
    <ErrorBoundary onReload={reload}>
      <Crash />
    </ErrorBoundary>,
  )
  expect(screen.getByRole('alert').textContent).not.toContain('secret internals')
  await userEvent.click(screen.getByRole('button', { name: 'Reload page' }))
  expect(reload).toHaveBeenCalledOnce()
})

it('uses the saved language', () => {
  window.localStorage.setItem('twiggy.language', 'hinglish')
  render(
    <ErrorBoundary>
      <Crash />
    </ErrorBoundary>,
  )
  expect(screen.getByRole('button', { name: 'Page reload karo' })).toBeTruthy()
})
