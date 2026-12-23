import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState, type ReactNode } from 'react'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, it, vi } from 'vitest'
import type { CartLine, CartView, OrderOut } from '../api/types'
import { LanguageProvider } from '../i18n/LanguageProvider'
import { CartPane } from './CartPane'
import { ComboBuilder } from './ComboBuilder'
import { DishRow } from './DishRow'
import { OrderBill } from './OrderBill'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

type Reply = (body: unknown) => Response

function serve(routes: Record<string, Reply>) {
  const calls: { route: string; body: unknown }[] = []
  vi.stubGlobal('fetch', (input: string, init?: RequestInit) => {
    const path = new URL(String(input), 'http://x').pathname
    const route = `${init?.method ?? 'GET'} ${path}`
    const body: unknown = typeof init?.body === 'string' ? JSON.parse(init.body) : null
    calls.push({ route, body })
    return Promise.resolve(routes[route]?.(body) ?? Response.json({}, { status: 404 }))
  })
  return calls
}

function show(node: ReactNode) {
  return render(
    <MemoryRouter>
      <LanguageProvider>{node}</LanguageProvider>
    </MemoryRouter>,
  )
}

function line(id: string, name: string, price = 200): CartLine {
  return { dish_id: id, name, unit_price: price, quantity: 1, line_total: price, diet_type: 'veg', is_jain: false }
}

function cartOf(...items: CartLine[]): CartView {
  const total = items.reduce((sum, item) => sum + item.line_total, 0)
  return {
    restaurant_id: 'r1',
    restaurant_name: 'Kitchen',
    items,
    item_count: items.length,
    subtotal: total,
    total_amount: total,
    requires_high_value_ack: false,
  }
}

function Cart() {
  const [cart, setCart] = useState(cartOf(line('d1', 'Curry')))
  return (
    <CartPane
      token="t"
      cart={cart}
      loading={false}
      busy={false}
      onCart={setCart}
      onPreview={() => Promise.resolve()}
      onError={() => undefined}
    />
  )
}

it('swaps a cart item in one tap and only offers the chips the server lists', async () => {
  const next = line('d2', 'Dal', 100)
  const calls = serve({
    'GET /api/cart/swaps': () => Response.json({ options: [{ dish_id: 'd1', kinds: ['cheaper'] }] }),
    'POST /api/cart/items/d1/swap': () => Response.json({ cart: cartOf(next), replacement: next }),
  })
  show(<Cart />)
  await userEvent.click(await screen.findByRole('button', { name: 'Cheaper: Curry' }))
  expect(await screen.findByText('Swapped Curry for Dal.')).toBeTruthy()
  expect(screen.queryByRole('button', { name: /Less spicy|Veg alternative/ })).toBeNull()
  expect(calls.find((call) => call.route.startsWith('POST'))?.body).toEqual({ kind: 'cheaper' })
})

it('says so inline when no safe swap exists', async () => {
  serve({
    'GET /api/cart/swaps': () => Response.json({ options: [{ dish_id: 'd1', kinds: ['veg'] }] }),
    'POST /api/cart/items/d1/swap': () => Response.json({ cart: cartOf(line('d1', 'Curry')), replacement: null }),
  })
  show(<Cart />)
  await userEvent.click(await screen.findByRole('button', { name: 'Veg alternative: Curry' }))
  expect(await screen.findByText('No safe veg dish here right now.')).toBeTruthy()
  expect(screen.getByText('Curry')).toBeTruthy()
})

const COMBO = {
  restaurant_id: 'r2',
  restaurant_name: 'Dosa House',
  eta_minutes: 30,
  items: [line('m', 'Dosa'), line('s', 'Vada', 80)],
  total_amount: 280,
}

it('finds a combo and asks before replacing another cart', async () => {
  const onCart = vi.fn()
  const calls = serve({
    'GET /api/combos': () => Response.json({ city: 'Pune', open_restaurants: 1, combos: [COMBO] }),
    'POST /api/combos/cart': (body) =>
      (body as { replace_cart: boolean }).replace_cart
        ? Response.json(cartOf(...COMBO.items))
        : Response.json({ code: 'RESTAURANT_CONFLICT', message: 'x' }, { status: 409 }),
  })
  show(<ComboBuilder token="t" budget={300} onCart={onCart} />)
  await userEvent.click(screen.getByRole('button', { name: 'Build a combo' }))
  await userEvent.click(screen.getByRole('button', { name: 'Find combos' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Add combo to cart' }))
  expect(onCart).not.toHaveBeenCalled()
  await userEvent.click(await screen.findByRole('button', { name: 'Yes, start afresh' }))
  expect(await screen.findByText('Combo added to your cart.')).toBeTruthy()
  expect(onCart).toHaveBeenCalledTimes(1)
  expect(calls.at(-1)?.body).toEqual({
    items: [
      { dish_id: 'm', quantity: 1 },
      { dish_id: 's', quantity: 1 },
    ],
    replace_cart: true,
  })
})

it.each([
  [0, 'No restaurant in your city is open right now.'],
  [3, 'No safe combo fits this budget right now. Try a higher amount.'],
])('explains an empty result with %i open restaurants', async (open, message) => {
  serve({ 'GET /api/combos': () => Response.json({ city: 'Pune', open_restaurants: open, combos: [] }) })
  show(<ComboBuilder token="t" budget={300} onCart={() => undefined} />)
  await userEvent.click(screen.getByRole('button', { name: 'Build a combo' }))
  await userEvent.click(screen.getByRole('button', { name: 'Find combos' }))
  expect(await screen.findByText(message)).toBeTruthy()
})

it('gives each person on a group bill a test QR for their share', async () => {
  const id = '1a2b3c4d-0000-4000-8000-000000000000'
  const share = (name: string, total: number) => ({
    participant_name: name,
    dish_id: 'd',
    dish_name: 'Dosa',
    quantity: 1,
    line_total: total,
  })
  serve({
    [`GET /api/orders/${id}/split`]: () =>
      Response.json({ lines: [share('Asha', 320), share('Ravi', 240)], unassigned_total: 50 }),
  })
  const order: OrderOut = {
    order_id: id,
    restaurant_id: 'r1',
    restaurant_name: 'Kitchen',
    items: [line('d', 'Dosa', 610)],
    subtotal: 610,
    total_amount: 610,
    status: 'PLACED',
    status_history: [],
    placed_at: '2026-01-01T10:00:00Z',
    eta_minutes: 35,
    estimated_delivery_at: '2026-01-01T10:35:00Z',
    delivery_address: null,
    can_cancel: true,
  }
  show(<OrderBill order={order} token="t" />)
  expect(await screen.findByText('Asha owes ₹320')).toBeTruthy()
  expect(screen.getByText('Ravi owes ₹240')).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Open the test payment page: Ravi' }).getAttribute('href')).toBe(
    '/pay/1a2b3c4d?participant=Ravi&amount=240.00',
  )
  expect(screen.getByText('₹50')).toBeTruthy()
})

it('shows why a dish is blocked next to its disabled action', () => {
  show(
    <DishRow
      name="Satay"
      price={200}
      dietType="nonveg"
      isJain={false}
      description={null}
      blockedReasons={['Non-veg', 'Contains Peanuts']}
      action={null}
    />,
  )
  expect(screen.getByText('Blocked: Non-veg, Contains Peanuts')).toBeTruthy()
})
