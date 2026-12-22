import { act, cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { BrowserRouter } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import App from './App'
import { AuthProvider } from './auth/AuthProvider'
import { returnPathFrom } from './auth/returnPath'
import { LanguageProvider } from './i18n/LanguageProvider'
import { ThemeProvider } from './theme/ThemeProvider'

const USER = { id: 'u1', email: 'a@example.com', name: 'Asha', diet: 'veg', allergens: [], city: 'Bengaluru', address: null, budget: null, is_eval: false }
const CART = { restaurant_id: null, restaurant_name: null, items: [], subtotal: 0, total_amount: 0, item_count: 0 }

function respond(url: string): Response {
  if (/\/api\/(auth\/(login|signup)|eval\/token)$/.test(url)) {
    return Response.json({ token: 'fresh' })
  }
  if (url.endsWith('/api/auth/me')) {
    return Response.json(USER)
  }
  if (url.endsWith('/api/cart')) {
    return Response.json(CART)
  }
  if (url.includes('/api/orders')) {
    return Response.json({ orders: [] })
  }
  if (url.includes('/api/restaurants?')) {
    return Response.json({ restaurants: [], applied_city: 'Bengaluru' })
  }
  return Response.json({}, { status: 404 })
}

function open(path: string) {
  window.history.pushState(null, '', path)
  render(
    <BrowserRouter>
      <ThemeProvider>
        <LanguageProvider>
          <AuthProvider>
            <App />
          </AuthProvider>
        </LanguageProvider>
      </ThemeProvider>
    </BrowserRouter>,
  )
}

const url = () => window.location.pathname + window.location.search

beforeEach(() => {
  window.sessionStorage.clear()
  window.localStorage.clear()
  vi.stubGlobal('fetch', (input: string) => Promise.resolve(respond(String(input))))
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

it.each(['/', '/profile', '/cart', '/orders?x=1', '/genie', '/restaurants/r1'])('sends %s to login without a new history entry', async (path) => {
  window.history.pushState(null, '', path)
  const before = window.history.length
  render(
    <BrowserRouter>
      <ThemeProvider>
        <LanguageProvider>
          <AuthProvider>
            <App />
          </AuthProvider>
        </LanguageProvider>
      </ThemeProvider>
    </BrowserRouter>,
  )
  await screen.findByText('Continue as guest')
  expect(url()).toBe('/login')
  expect(window.history.length).toBe(before)
  await userEvent.click(screen.getByText('Continue as guest'))
  await waitFor(() => expect(url()).toBe(path))
  expect(window.history.length).toBe(before)
})

it.each(['Sign in', 'Sign up'])('returns to the requested page after %s', async (tab) => {
  open('/orders')
  const user = userEvent.setup()
  await user.click(await screen.findByRole('tab', { name: tab }))
  await user.type(screen.getByLabelText('Email'), 'a@example.com')
  await user.type(screen.getByLabelText('Password'), 'password-123')
  await user.click(screen.getByRole('button', { name: tab === 'Sign in' ? 'Sign in' : 'Create account' }))
  expect(await screen.findByText('No orders yet')).toBeTruthy()
  expect(url()).toBe('/orders')
})

it('follows browser back and forward while signed in', async () => {
  window.sessionStorage.setItem('twiggy.token', 'saved')
  open('/orders')
  await screen.findByText('No orders yet')
  await userEvent.click(screen.getAllByRole('link', { name: 'Asha' })[0]!)
  await screen.findByRole('heading', { name: 'Profile' })
  act(() => window.history.back())
  expect(await screen.findByText('No orders yet')).toBeTruthy()
  act(() => window.history.forward())
  expect(await screen.findByRole('heading', { name: 'Profile' })).toBeTruthy()
})

it('skips the login page when already signed in', async () => {
  window.sessionStorage.setItem('twiggy.token', 'saved')
  open('/login')
  await waitFor(() => expect(url()).toBe('/'))
})

it.each([null, {}, { from: 'https://evil.example' }, { from: '//evil.example' }, { from: '/\\evil.example' }, { from: '/login?x=1' }])(
  'falls back to home for an unusable return path: %j',
  (state) => {
    expect(returnPathFrom(state)).toBe('/')
  },
)
