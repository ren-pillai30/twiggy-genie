import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import type { UserOut } from '../api/types'
import { LanguageProvider } from '../i18n/LanguageProvider'
import { LANGUAGE_KEY } from '../i18n/stored'
import { SafetyShield } from './SafetyShield'

const user = { diet: 'veg', allergens: ['peanut'], city: null } as unknown as UserOut

function show(blocked: number) {
  const shield = { city: null, checked_count: 600, blocked_count: blocked, diet_count: 170, allergen_count: 90 }
  vi.stubGlobal('fetch', () => Promise.resolve(new Response(JSON.stringify(shield), { status: 200 })))
  render(<SafetyShield token="t" user={user} />, { wrapper: LanguageProvider })
}

afterEach(() => {
  cleanup()
  window.localStorage.clear()
  vi.unstubAllGlobals()
})

it('explains how overlapping counts add up to the total', async () => {
  show(258)
  expect(await screen.findByText(/170 do not fit your diet, 90 contain your allergens\. 2 match both.*258 in total/)).toBeTruthy()
})

it('explains the overlap in Hinglish', async () => {
  window.localStorage.setItem(LANGUAGE_KEY, 'hinglish')
  show(258)
  expect(await screen.findByText(/2 dono mein aati hain.*total 258/)).toBeTruthy()
})

it('leaves the overlap out when nothing matches both', async () => {
  show(260)
  expect(await screen.findByText(/90 contain your allergens\.$/)).toBeTruthy()
  expect(screen.queryByText(/match both/)).toBeNull()
})
