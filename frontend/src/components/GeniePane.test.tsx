import { act, cleanup, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { LanguageProvider } from '../i18n/LanguageProvider'
import type { ChatEntry, GenieActivity } from '../state/genie'
import { GeniePane } from './GeniePane'

const ENTRIES: ChatEntry[] = [
  { id: 'u1', role: 'user', text: 'dosa', tone: 'normal' },
  { id: 'a1', role: 'assistant', text: '', tone: 'normal' },
]

function show(activity: GenieActivity, entries = ENTRIES) {
  render(
    <GeniePane
      entries={entries}
      streaming
      activity={activity}
      initialDraft=""
      onSend={() => undefined}
      onStop={() => undefined}
    />,
    { wrapper: LanguageProvider },
  )
}

beforeEach(() => {
  Element.prototype.scrollTo = () => undefined
  vi.useFakeTimers()
})

afterEach(() => {
  cleanup()
  vi.useRealTimers()
})

it('blames the server only while no reply stream is open', () => {
  show({ kind: 'connecting' })
  expect(screen.getByText('Genie is thinking…')).toBeTruthy()
  act(() => vi.advanceTimersByTime(5000))
  expect(screen.getByText(/Waking up the server/)).toBeTruthy()
})

it('names the current step however long it takes', () => {
  show({ kind: 'tool', name: 'search_restaurants' })
  act(() => vi.advanceTimersByTime(10_000))
  expect(screen.getByText('Searching restaurants…')).toBeTruthy()
  expect(screen.queryByText(/Waking up the server/)).toBeNull()
})

it('keeps showing progress under text that came before a tool call', () => {
  show({ kind: 'tool', name: 'unlisted_tool' }, [ENTRIES[0]!, { ...ENTRIES[1]!, text: 'Let me check.' }])
  expect(screen.getByText('Let me check.')).toBeTruthy()
  expect(screen.getByText('Genie is thinking…')).toBeTruthy()
})
