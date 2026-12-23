import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import type { UsualOrder } from '../api/types'
import { LanguageProvider } from '../i18n/LanguageProvider'
import { mealAt, suggestedTerms } from '../suggestions'
import { DiscoverPage } from './DiscoverPage'

const USUAL: UsualOrder = {
  order_id: 'o1',
  restaurant_id: 'r1',
  restaurant_name: 'Dosa House',
  order_count: 3,
  items: [{ dish_id: 'd1', name: 'Masala Dosa', quantity: 2 }],
}

function show(usuals: UsualOrder[], weather: () => Promise<Response>) {
  vi.stubGlobal('fetch', (url: string) => {
    if (url.endsWith('/api/weather')) {
      return weather()
    }
    return Promise.resolve(
      Response.json(url.endsWith('/usual') ? { usuals } : { restaurants: [], applied_city: 'Pune' }),
    )
  })
  render(
    <MemoryRouter>
      <LanguageProvider>
        <DiscoverPage token="token" user={null} onCart={() => undefined} />
      </LanguageProvider>
    </MemoryRouter>,
  )
}

const rainy = () =>
  Promise.resolve(Response.json({ city: 'Pune', weather: { temperature_c: 23.6, condition: 'rainy', mood: 'rainy' } }))

beforeEach(() => window.localStorage.clear())

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

it.each([
  ['2026-01-01T02:30:00Z', 'breakfast'],
  ['2026-01-01T05:30:00Z', 'lunch'],
  ['2026-01-01T10:30:00Z', 'snack'],
  ['2026-01-01T13:30:00Z', 'dinner'],
  ['2026-01-01T17:30:00Z', 'late'],
  ['2026-01-01T18:45:00Z', 'late'],
])('reads %s as %s in IST', (iso, meal) => {
  expect(mealAt(new Date(iso))).toBe(meal)
})

it('puts weather picks first without repeating a dish', () => {
  expect(suggestedTerms('snack', 'rainy')).toEqual(['Vada', 'Chaat', 'Pav'])
  expect(suggestedTerms('dinner', null)).toEqual(['Paneer', 'Dal', 'Biryani'])
})

it('shows the usual order and live weather, then hides both while searching', async () => {
  show([USUAL], rainy)
  expect(await screen.findByText('Dosa House')).toBeTruthy()
  expect(screen.getByText('Ordered 3 times')).toBeTruthy()
  expect(await screen.findByText('24°C · Pune')).toBeTruthy()
  await userEvent.click(screen.getByRole('button', { name: 'Vada' }))
  expect((screen.getByRole('searchbox') as HTMLInputElement).value).toBe('Vada')
  expect(screen.queryByText('Dosa House')).toBeNull()
})

it.each([
  ['fails', () => Promise.reject(new TypeError('offline'))],
  ['is unavailable', () => Promise.resolve(Response.json({ city: 'Pune', weather: null }))],
  ['never answers', () => new Promise<Response>(() => undefined)],
])('keeps time-of-day suggestions when weather %s', async (_, weather) => {
  show([], weather)
  expect(screen.getByText('A few ideas to get you started:')).toBeTruthy()
  await waitFor(() => expect(screen.getByText(/No restaurants deliver/)).toBeTruthy())
  expect(screen.queryByText(/°C/)).toBeNull()
  expect(screen.queryByText('Your usual')).toBeNull()
})

it('follows the Hinglish toggle', async () => {
  window.localStorage.setItem('twiggy.language', 'hinglish')
  show([USUAL], rainy)
  expect(await screen.findByText('Aapka usual')).toBeTruthy()
  expect(await screen.findByText('Bahar baarish hai. Kuch garam aur crispy?')).toBeTruthy()
})
