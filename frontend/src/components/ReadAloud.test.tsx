import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { LanguageProvider } from '../i18n/LanguageProvider'
import { LANGUAGE_KEY } from '../i18n/stored'
import type { ChatEntry } from '../state/genie'
import { GeniePane } from './GeniePane'

class FakeUtterance {
  voice: { lang: string } | null = null
  lang = ''
  onend: (() => void) | null = null
  onerror: (() => void) | null = null
  readonly text: string

  constructor(text: string) {
    this.text = text
  }
}

const ENTRIES: ChatEntry[] = [
  { id: 'u1', role: 'user', text: 'dosa', tone: 'normal' },
  { id: 'a1', role: 'assistant', text: 'Try **Masala Dosa**. It is ₹180.', tone: 'normal' },
  { id: 'n1', role: 'notice', text: 'Saved', tone: 'normal' },
  { id: 'a2', role: 'assistant', text: 'Anything else?', tone: 'normal' },
]

let spoken: FakeUtterance[]
let voices: { lang: string }[]
const cancel = vi.fn()

function pane(streaming = false) {
  return (
    <GeniePane entries={ENTRIES} streaming={streaming} activity={null} initialDraft="" onSend={vi.fn()} onStop={vi.fn()} />
  )
}

const show = () => render(pane(), { wrapper: LanguageProvider })
const readButtons = () => screen.queryAllByRole('button', { name: 'Read reply aloud' })

beforeEach(() => {
  Element.prototype.scrollTo = () => undefined
  spoken = []
  voices = [{ lang: 'en-US' }, { lang: 'en_IN' }, { lang: 'hi-IN' }]
  cancel.mockClear()
  vi.stubGlobal('SpeechSynthesisUtterance', FakeUtterance)
  vi.stubGlobal('speechSynthesis', {
    getVoices: () => voices,
    speak: (utterance: FakeUtterance) => spoken.push(utterance),
    cancel,
  })
})

afterEach(() => {
  cleanup()
  window.localStorage.clear()
  vi.unstubAllGlobals()
})

it('reads a reply without markdown in an Indian English voice, then resets', () => {
  show()
  expect(readButtons()).toHaveLength(2)
  fireEvent.click(readButtons()[0]!)
  expect(spoken.map((item) => item.text)).toEqual(['Try Masala Dosa.', 'It is ₹180.'])
  expect(spoken[0]!.voice?.lang).toBe('en_IN')
  expect(screen.getAllByRole('button', { name: 'Stop reading' })).toHaveLength(1)
  act(() => spoken[1]!.onend?.())
  expect(screen.queryByRole('button', { name: 'Stop reading' })).toBeNull()
})

it('prefers a Hindi voice in Hinglish mode', () => {
  window.localStorage.setItem(LANGUAGE_KEY, 'hinglish')
  show()
  fireEvent.click(screen.getAllByRole('button', { name: 'Jawab padhkar sunao' })[0]!)
  expect(spoken[0]!.voice?.lang).toBe('hi-IN')
})

it('leaves the browser default voice when no Indian voice exists', () => {
  voices = [{ lang: 'en-US' }]
  show()
  fireEvent.click(readButtons()[0]!)
  expect(spoken[0]!.voice).toBeNull()
  expect(spoken[0]!.lang).toBe('')
})

it('stops on a second press and ignores late events from a replaced reply', () => {
  show()
  fireEvent.click(readButtons()[0]!)
  const replaced = spoken[1]!
  fireEvent.click(readButtons()[0]!)
  expect(cancel).toHaveBeenCalledTimes(1)
  act(() => replaced.onerror?.())
  fireEvent.click(screen.getByRole('button', { name: 'Stop reading' }))
  expect(cancel).toHaveBeenCalledTimes(2)
  expect(readButtons()).toHaveLength(2)
})

it('stops for a new turn and hides the button on the reply being written', () => {
  const { rerender } = show()
  fireEvent.click(readButtons()[0]!)
  rerender(pane(true))
  expect(cancel).toHaveBeenCalledTimes(1)
  expect(readButtons()).toHaveLength(1)
})

it('stops when the chat is closed', () => {
  const { unmount } = show()
  fireEvent.click(readButtons()[0]!)
  unmount()
  expect(cancel).toHaveBeenCalledTimes(1)
})

it('hides the button where the browser cannot speak', () => {
  vi.stubGlobal('speechSynthesis', undefined)
  show()
  expect(readButtons()).toHaveLength(0)
})
