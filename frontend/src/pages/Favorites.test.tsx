import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, expect, it, vi } from 'vitest'
import type { RestaurantSummary } from '../api/types'
import { FavoritesProvider } from '../components/FavoritesProvider'
import { LanguageProvider } from '../i18n/LanguageProvider'
import { DiscoverPage } from './DiscoverPage'
import { MenuPage } from './MenuPage'

const onError = vi.fn()

function restaurant(id: string, name: string): RestaurantSummary {
  return {
    id,
    name,
    city: 'Pune',
    area: null,
    cuisines: ['south indian'],
    rating: 4.5,
    price_band: null,
    is_open_now: true,
    opens_at: null,
    open_time: null,
    close_time: null,
    distance_km: null,
    eta_minutes: 30,
    safe_dish_count: 3,
    min_safe_price: 100,
    untrusted_vendor_description: null,
    vendor_text_redacted: false,
  }
}

const ALL = [restaurant('r1', 'Dosa House'), restaurant('r2', 'Thali Point')]

function open(saved: string[], healthy = true) {
  const server = new Set(saved)
  const writes: string[] = []
  vi.stubGlobal('fetch', (input: string, init?: RequestInit) => {
    const url = String(input)
    const method = init?.method ?? 'GET'
    if (url.includes('/api/favorites')) {
      if (method === 'GET') {
        return Promise.resolve(Response.json({ favorites: [...server].map((id) => ({ restaurant_id: id })) }))
      }
      const id = url.split('/').at(-1) ?? ''
      writes.push(`${method} ${id}`)
      if (!healthy) {
        return Promise.resolve(Response.json({ code: 'X', message: 'Nope' }, { status: 500 }))
      }
      if (method === 'POST') {
        server.add(id)
      } else {
        server.delete(id)
      }
      return Promise.resolve(Response.json({ restaurant_id: id, is_favorite: method === 'POST' }))
    }
    if (url.includes('/menu')) {
      return Promise.resolve(Response.json({ restaurant: ALL[0], dishes: [], hidden_unsafe_count: 0 }))
    }
    if (url.includes('/api/restaurants?')) {
      const only = url.includes('favorites_only=true')
      const restaurants = ALL.filter((item) => !only || server.has(item.id))
      return Promise.resolve(Response.json({ restaurants, applied_city: 'Pune' }))
    }
    return Promise.resolve(Response.json({}, { status: 404 }))
  })
  render(
    <MemoryRouter>
      <LanguageProvider>
        <FavoritesProvider token="token" onError={onError}>
          <Routes>
            <Route index element={<DiscoverPage token="token" user={null} onCart={() => undefined} />} />
            <Route
              path="restaurants/:restaurantId"
              element={
                <MenuPage
                  token="token"
                  user={null}
                  cart={null}
                  cartLoading={false}
                  genieBusy={false}
                  onCart={() => undefined}
                  onReview={() => Promise.resolve()}
                  onAsk={() => undefined}
                />
              }
            />
          </Routes>
        </FavoritesProvider>
      </LanguageProvider>
    </MemoryRouter>,
  )
  return writes
}

const heart = (name: string) => screen.findByRole('button', { name: `Favorite: ${name}` })
const pressed = async (name: string) => (await heart(name)).getAttribute('aria-pressed')

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  onError.mockClear()
})

it('saves from a card without opening it and stays in sync on the menu page', async () => {
  const writes = open([])
  await waitFor(async () => expect(((await heart('Dosa House')) as HTMLButtonElement).disabled).toBe(false))
  await userEvent.click(await heart('Dosa House'))
  expect(await pressed('Dosa House')).toBe('true')
  expect(writes).toEqual(['POST r1'])
  await userEvent.click(screen.getByRole('link', { name: /Dosa House/ }))
  await screen.findByRole('heading', { level: 1, name: 'Dosa House' })
  expect(await pressed('Dosa House')).toBe('true')
  await userEvent.click(await heart('Dosa House'))
  expect(await pressed('Dosa House')).toBe('false')
  expect(writes).toEqual(['POST r1', 'DELETE r1'])
})

it('rolls the heart back when saving fails', async () => {
  open([], false)
  await waitFor(async () => expect(((await heart('Dosa House')) as HTMLButtonElement).disabled).toBe(false))
  await userEvent.click(await heart('Dosa House'))
  await waitFor(() => expect(onError).toHaveBeenCalledTimes(1))
  expect(await pressed('Dosa House')).toBe('false')
})

it('filters to favorites and drops a restaurant once it is unsaved', async () => {
  open(['r2'])
  await screen.findByText('Dosa House')
  await userEvent.click(screen.getByRole('button', { name: 'Favorites' }))
  expect(await pressed('Thali Point')).toBe('true')
  expect(screen.queryByText('Dosa House')).toBeNull()
  await userEvent.click(await heart('Thali Point'))
  expect(await screen.findByText(/No favorites yet/)).toBeTruthy()
})
