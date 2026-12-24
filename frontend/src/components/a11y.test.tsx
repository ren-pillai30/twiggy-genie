import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'
import { AuthProvider } from '../auth/AuthProvider'
import { LanguageProvider } from '../i18n/LanguageProvider'
import { AuthDialog } from './AuthDialog'
import { GeniePane } from './GeniePane'

afterEach(cleanup)

it('moves between sign-in tabs with the arrow keys', async () => {
  const user = userEvent.setup()
  render(
    <LanguageProvider>
      <AuthProvider>
        <AuthDialog initialMode="guest" city={null} onClose={vi.fn()} />
      </AuthProvider>
    </LanguageProvider>,
  )
  screen.getByRole('tab', { name: 'Guest' }).focus()
  await user.keyboard('{ArrowRight}')
  const signIn = screen.getByRole('tab', { name: 'Sign in' })
  expect(document.activeElement).toBe(signIn)
  expect(signIn.getAttribute('aria-selected')).toBe('true')
  expect(screen.getByRole('tabpanel', { name: 'Sign in' })).toBeTruthy()
  await user.keyboard('{ArrowLeft}{ArrowLeft}')
  expect(document.activeElement).toBe(screen.getByRole('tab', { name: 'Sign up' }))
})

it('announces the chat feed politely and waits for a reply to finish', () => {
  Element.prototype.scrollTo = () => undefined
  const props = { entries: [], initialDraft: '', onSend: vi.fn(), onStop: vi.fn() }
  const { rerender } = render(<GeniePane {...props} streaming activity={null} />, { wrapper: LanguageProvider })
  const feed = screen.getByRole('log', { name: 'Ask Genie' })
  expect(feed.getAttribute('aria-live')).toBe('polite')
  expect(feed.getAttribute('aria-busy')).toBe('true')
  rerender(<GeniePane {...props} streaming activity={{ kind: 'thinking' }} />)
  expect(feed.getAttribute('aria-busy')).toBe('false')
})
