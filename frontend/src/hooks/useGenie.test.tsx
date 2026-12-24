import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { GeniePane } from '../components/GeniePane'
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

it('resends a failed message without repeating it in the chat', async () => {
  const user = userEvent.setup()
  Element.prototype.scrollTo = () => undefined
  const frame = (type: string, data: unknown) => `event: ${type}\ndata: ${JSON.stringify(data)}\n\n`
  const failed =
    frame('session', { session_id: 's1' }) +
    frame('token', { text: 'Let me' }) +
    frame('error', { code: 'LLM_UNAVAILABLE', message: 'Cannot reach the assistant.', retryable: true }) +
    frame('done', {})
  const answered = frame('session', { session_id: 's1' }) + frame('token', { text: 'Try the dosa.' }) + frame('done', {})
  const replies = [failed, failed, answered]
  vi.stubGlobal('fetch', (url: string, init: RequestInit) => {
    if (!String(url).endsWith('/api/chat')) {
      return Promise.resolve(new Response('{}', { status: 404 }))
    }
    chatBodies.push(JSON.parse(String(init.body)))
    return Promise.resolve(new Response(replies.shift(), { status: 200 }))
  })

  function Chat() {
    const { state, send, retry, stop } = useGenie('token')
    return (
      <GeniePane
        entries={state.entries}
        streaming={state.streaming}
        activity={state.activity}
        initialDraft=""
        onSend={(message) => void send(message)}
        onRetry={(notice) => void retry(notice)}
        onStop={stop}
      />
    )
  }
  render(<Chat />, { wrapper: LanguageProvider })
  await user.type(screen.getByRole('textbox'), 'something spicy{Enter}')
  const name = 'Retry: Retry your last message'
  await user.click(await screen.findByRole('button', { name }))
  await waitFor(() => expect(chatBodies).toHaveLength(2))
  expect(document.activeElement).toBe(screen.getByRole('textbox'))
  const again = await screen.findByRole('button', { name })
  expect(screen.getAllByText('something spicy')).toHaveLength(1)
  expect(screen.getAllByText('Cannot reach the assistant.')).toHaveLength(1)

  await user.click(again)
  expect(await screen.findByText('Try the dosa.')).toBeTruthy()
  expect(screen.getAllByText('something spicy')).toHaveLength(1)
  expect(screen.queryByText('Cannot reach the assistant.')).toBeNull()
  expect(screen.queryByText('Let me')).toBeNull()
  expect(screen.queryByRole('button', { name })).toBeNull()
  expect(chatBodies.slice(1)).toEqual(
    Array.from({ length: 2 }, () => ({ message: 'something spicy', language: 'english', session_id: 's1' })),
  )
})
