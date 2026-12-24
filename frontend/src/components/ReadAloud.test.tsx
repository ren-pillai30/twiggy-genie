import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { LanguageProvider } from '../i18n/LanguageProvider'
import { LANGUAGE_KEY } from '../i18n/stored'
import type { ChatEntry } from '../state/genie'
import { GeniePane } from './GeniePane'

class FakeUtterance {
  voice: { lang: string } | null = null
  lang = ''
  onstart: (() => void) | null = null
  onend: (() => void) | null = null
  onerror: ((event: { error: string }) => void) | null = null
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
let calls: string[]
let paused: boolean
let voiceEvents: EventTarget

const cancels = () => calls.filter((name) => name === 'cancel').length

function pane(streaming = false) {
  return (
    <GeniePane entries={ENTRIES} streaming={streaming} activity={null} initialDraft="" onSend={vi.fn()} onStop={vi.fn()} />
  )
}

const show = () => render(pane(), { wrapper: LanguageProvider })
const press = async (name = 'Read reply aloud') => {
  await act(async () => {
    fireEvent.click(screen.getAllByRole('button', { name })[0]!)
  })
}
const stopButton = () => screen.queryByRole('button', { name: 'Stop reading' })
const readButtons = () => screen.queryAllByRole('button', { name: 'Read reply aloud' })

beforeEach(() => {
  Element.prototype.scrollTo = () => undefined
  spoken = []
  voices = [{ lang: 'en-US' }, { lang: 'en_IN' }, { lang: 'hi-IN' }]
  calls = []
  paused = false
  voiceEvents = new EventTarget()
  vi.stubGlobal('SpeechSynthesisUtterance', FakeUtterance)
  vi.stubGlobal('speechSynthesis', {
    getVoices: () => voices,
    addEventListener: voiceEvents.addEventListener.bind(voiceEvents),
    removeEventListener: voiceEvents.removeEventListener.bind(voiceEvents),
    get paused() {
      return paused
    },
    resume: () => {
      calls.push('resume')
      paused = false
    },
    cancel: () => calls.push('cancel'),
    speak: (utterance: FakeUtterance) => {
      calls.push('speak')
      spoken.push(utterance)
    },
  })
})

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  window.localStorage.clear()
  vi.unstubAllGlobals()
})

it('reads a reply one sentence at a time in an Indian English voice, then resets', async () => {
  show()
  expect(readButtons()).toHaveLength(2)
  await press()
  expect(spoken.map((item) => item.text)).toEqual(['Try Masala Dosa.'])
  expect(spoken[0]!.voice?.lang).toBe('en_IN')
  act(() => spoken[0]!.onend?.())
  expect(spoken[1]!.text).toBe('It is ₹180.')
  expect(calls).toEqual(['cancel', 'speak', 'speak'])
  expect(stopButton()).toBeTruthy()
  act(() => spoken[1]!.onend?.())
  expect(stopButton()).toBeNull()
})

it('cancels and resumes a paused browser queue before speaking', async () => {
  paused = true
  show()
  await press()
  expect(calls).toEqual(['cancel', 'resume', 'speak'])
})

it('prefers a Hindi voice in Hinglish mode', async () => {
  window.localStorage.setItem(LANGUAGE_KEY, 'hinglish')
  show()
  await press('Jawab padhkar sunao')
  expect(spoken[0]!.voice?.lang).toBe('hi-IN')
})

it('leaves the browser default voice when no Indian voice exists', async () => {
  voices = [{ lang: 'en-US' }]
  show()
  await press()
  expect(spoken[0]!.voice).toBeNull()
  expect(spoken[0]!.lang).toBe('')
})

it('waits for voices that load late', async () => {
  const loaded = voices
  voices = []
  show()
  await press()
  expect(spoken).toEqual([])
  expect(stopButton()).toBeTruthy()
  voices = loaded
  await act(async () => {
    voiceEvents.dispatchEvent(new Event('voiceschanged'))
  })
  expect(spoken[0]!.voice?.lang).toBe('en_IN')
})

it('speaks in the default voice when voices never load, unless stopped first', async () => {
  vi.useFakeTimers()
  voices = []
  show()
  await press()
  await press('Stop reading')
  await act(() => vi.advanceTimersByTimeAsync(1000))
  expect(spoken).toEqual([])
  await press()
  await act(() => vi.advanceTimersByTimeAsync(1000))
  expect(spoken).toHaveLength(1)
  expect(spoken[0]!.voice).toBeNull()
})

it.each(['interrupted', 'language-unavailable'])(
  'repeats the sentence in the default voice when the chosen voice fails with %s, then resets',
  async (error) => {
    show()
    await press()
    act(() => spoken[0]!.onerror?.({ error }))
    expect(spoken[1]).toMatchObject({ text: 'Try Masala Dosa.', voice: null })
    expect(calls).toEqual(['cancel', 'speak', 'cancel', 'speak'])
    expect(stopButton()).toBeTruthy()
    act(() => spoken[1]!.onerror?.({ error }))
    expect(spoken).toHaveLength(2)
    expect(stopButton()).toBeNull()
  },
)

it('does not stay stuck when the browser never starts speaking', async () => {
  vi.useFakeTimers()
  show()
  await press()
  act(() => vi.advanceTimersByTime(5000))
  expect(spoken[1]!.voice).toBeNull()
  act(() => vi.advanceTimersByTime(5000))
  expect(stopButton()).toBeNull()
})

it('stops on a second press and ignores late events from a replaced reply', async () => {
  show()
  await press()
  const replaced = spoken[0]!
  await press()
  expect(spoken[1]!.text).toBe('Anything else?')
  act(() => replaced.onerror?.({ error: 'interrupted' }))
  expect(spoken).toHaveLength(2)
  await press('Stop reading')
  act(() => spoken[1]!.onerror?.({ error: 'canceled' }))
  expect(calls.at(-1)).toBe('cancel')
  expect(spoken).toHaveLength(2)
  expect(readButtons()).toHaveLength(2)
})

it('stops for a new turn and hides the button on the reply being written', async () => {
  const { rerender } = show()
  await press()
  rerender(pane(true))
  expect(cancels()).toBe(2)
  expect(readButtons()).toHaveLength(1)
})

it('stops when the chat is closed', async () => {
  const { unmount } = show()
  await press()
  unmount()
  expect(cancels()).toBe(2)
})

it('hides the button where the browser cannot speak', () => {
  vi.stubGlobal('speechSynthesis', undefined)
  show()
  expect(readButtons()).toHaveLength(0)
})
