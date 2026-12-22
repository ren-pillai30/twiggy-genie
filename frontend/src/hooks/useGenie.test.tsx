import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { LanguageToggle } from '../components/LanguageToggle'
import { LanguageProvider } from '../i18n/LanguageProvider'
import { useGenie } from './useGenie'

function Probe() {
  const { send } = useGenie('token')
  return (
    <>
      <LanguageToggle />
      <button type="button" onClick={() => void send('hello')}>
        ask
      </button>
    </>
  )
}

const chatBodies: unknown[] = []

beforeEach(() => {
  chatBodies.length = 0
  window.localStorage.clear()
  vi.stubGlobal('fetch', (url: string, init: RequestInit) => {
    if (String(url).endsWith('/api/chat')) {
      chatBodies.push(JSON.parse(String(init.body)))
    }
    return Promise.resolve(new Response('{}', { status: 503 }))
  })
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

it('sends the highlighted language with every message', async () => {
  const user = userEvent.setup()
  render(<Probe />, { wrapper: LanguageProvider })
  const pressed = (name: string) => screen.getByRole('button', { name }).getAttribute('aria-pressed')

  expect([pressed('English'), pressed('Hinglish')]).toEqual(['true', 'false'])
  await user.click(screen.getByText('ask'))
  await waitFor(() => expect(chatBodies).toEqual([{ message: 'hello', language: 'english' }]))

  await user.click(screen.getByRole('button', { name: 'Hinglish' }))
  expect([pressed('English'), pressed('Hinglish')]).toEqual(['false', 'true'])
  await user.click(screen.getByText('ask'))
  await waitFor(() => expect(chatBodies[1]).toEqual({ message: 'hello', language: 'hinglish' }))
})
