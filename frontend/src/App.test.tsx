import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react'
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
  Element.prototype.scrollTo = () => undefined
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
  await userEvent.click(await screen.findByRole('button', { name: 'Guest' }))
  expect(url()).toBe('/login')
  expect(window.history.length).toBe(before)
  await userEvent.click(screen.getByText('Continue as guest'))
  await waitFor(() => expect(url()).toBe(path))
  expect(window.history.length).toBe(before)
})

it.each(['Sign in', 'Sign up'])('returns to the requested page after %s', async (tab) => {
  open('/orders')
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: 'Sign in' }))
  const dialog = within(screen.getByRole('dialog'))
  await user.click(dialog.getByRole('tab', { name: tab }))
  await user.type(screen.getByLabelText('Email'), 'a@example.com')
  await user.type(screen.getByLabelText('Password'), 'password-123')
  await user.click(dialog.getByRole('button', { name: tab === 'Sign in' ? 'Sign in' : 'Create account' }))
  expect(await screen.findByText('No orders yet')).toBeTruthy()
  expect(url()).toBe('/orders')
})

function recordRequests() {
  const calls: { url: string; method: string; body: unknown }[] = []
  vi.stubGlobal('fetch', (input: string, init?: RequestInit) => {
    const body: unknown = typeof init?.body === 'string' ? JSON.parse(init.body) : null
    calls.push({ url: String(input), method: init?.method ?? 'GET', body })
    return Promise.resolve(respond(String(input)))
  })
  return calls
}

it('keeps the landing city and search through the guest flow', async () => {
  const calls = recordRequests()
  open('/')
  const user = userEvent.setup()
  await user.type(await screen.findByLabelText('City'), 'Pune')
  await user.type(screen.getByRole('searchbox'), 'dal & rice{Enter}')
  await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Continue as guest' }))
  await waitFor(() => expect(url()).toBe('/?q=dal+%26+rice'))
  expect(await screen.findByDisplayValue('dal & rice')).toBeTruthy()
  expect(calls.find((call) => call.url.endsWith('/api/eval/token'))?.body).toMatchObject({ city: 'Pune' })
  await waitFor(() => expect(calls.some((call) => call.url.includes('query=dal+%26+rice'))).toBe(true))
})

it('applies the landing city when signing in to an existing account', async () => {
  const calls = recordRequests()
  open('/')
  const user = userEvent.setup()
  await user.type(await screen.findByLabelText('City'), 'Pune')
  await user.click(screen.getByRole('button', { name: 'Sign in' }))
  const dialog = within(screen.getByRole('dialog'))
  await user.type(dialog.getByLabelText('Email'), 'a@example.com')
  await user.type(dialog.getByLabelText('Password'), 'password-123')
  await user.click(dialog.getByRole('button', { name: 'Sign in' }))
  await waitFor(() => expect(url()).toBe('/'))
  expect(calls.find((call) => call.method === 'PATCH')?.body).toMatchObject({ city: 'Pune', name: 'Asha', diet: 'veg' })
})

it('opens Genie with the typed request from its landing card', async () => {
  open('/')
  const user = userEvent.setup()
  await user.type(await screen.findByRole('searchbox'), 'kuch spicy')
  await user.click(screen.getByRole('button', { name: 'Ask Genie' }))
  await user.click(screen.getByRole('button', { name: 'Continue as guest' }))
  await waitFor(() => expect(url()).toBe('/genie'))
  expect(await screen.findByDisplayValue('kuch spicy')).toBeTruthy()
})

it('forgets a dismissed card target and returns to the requested page', async () => {
  open('/orders')
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: 'Group order' }))
  await user.keyboard('{Escape}')
  expect(screen.queryByRole('dialog')).toBeNull()
  await user.click(screen.getByRole('button', { name: 'Guest' }))
  await user.click(screen.getByRole('button', { name: 'Continue as guest' }))
  await waitFor(() => expect(url()).toBe('/orders'))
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

it('keeps the Ask Genie name in Hinglish and offers starters that work on the first message', async () => {
  window.sessionStorage.setItem('twiggy.token', 'saved')
  window.localStorage.setItem('twiggy.language', 'hinglish')
  open('/genie')
  expect(await screen.findByRole('link', { name: 'Ask Genie' })).toBeTruthy()
  expect(screen.getByRole('heading', { name: 'Ask Genie' })).toBeTruthy()
  expect(screen.getByRole('button', { name: '₹400 ke andar combo banao' })).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Do kar do' })).toBeNull()
})

it('traps focus in the mobile menu and returns it on Escape', async () => {
  window.sessionStorage.setItem('twiggy.token', 'saved')
  open('/orders')
  const user = userEvent.setup()
  const toggle = await screen.findByRole('button', { name: 'Open navigation' })
  await user.click(toggle)
  const drawer = document.getElementById('nav-drawer')!
  expect(drawer.contains(document.activeElement)).toBe(true)
  await user.tab({ shift: true })
  expect(document.activeElement?.textContent).toBe('Sign out')
  await user.tab()
  expect(document.activeElement?.textContent).toBe('Explore')
  await user.keyboard('{Escape}')
  expect(document.getElementById('nav-drawer')).toBeNull()
  expect(document.activeElement).toBe(toggle)
})

function failing(times: number, failure: () => Promise<Response>) {
  const seen = new Map<string, number>()
  vi.stubGlobal('fetch', (input: string) => {
    const count = (seen.get(String(input)) ?? 0) + 1
    seen.set(String(input), count)
    return count <= times ? failure() : Promise.resolve(respond(String(input)))
  })
}

it.each([
  ['a dropped connection', () => Promise.reject(new TypeError('Failed to fetch'))],
  ['a gateway error', () => Promise.resolve(new Response('<html>', { status: 502 }))],
])('opens Genie normally after %s during a server restart', async (_, failure) => {
  window.sessionStorage.setItem('twiggy.token', 'saved')
  failing(1, failure)
  open('/genie')
  expect(await screen.findByRole('link', { name: 'Asha' }, { timeout: 4000 })).toBeTruthy()
  expect(screen.getByRole('button', { name: /Bengaluru/ })).toBeTruthy()
  await waitFor(() => expect(screen.queryByRole('alert')).toBeNull())
})

it('asks to retry instead of showing a half signed-in page when the server stays down', async () => {
  vi.useFakeTimers()
  try {
    window.sessionStorage.setItem('twiggy.token', 'saved')
    failing(7, () => Promise.reject(new TypeError('Failed to fetch')))
    open('/genie')
    await act(() => vi.advanceTimersByTimeAsync(60_000))
    expect(screen.getByRole('heading', { name: 'Can’t reach the server' })).toBeTruthy()
    expect(screen.queryByRole('link', { name: 'Ask Genie' })).toBeNull()
    expect(window.sessionStorage.getItem('twiggy.token')).toBe('saved')
    act(() => screen.getByRole('button', { name: 'Retry' }).click())
    await act(() => vi.advanceTimersByTimeAsync(60_000))
    expect(screen.getByRole('link', { name: 'Asha' })).toBeTruthy()
  } finally {
    vi.useRealTimers()
  }
})
