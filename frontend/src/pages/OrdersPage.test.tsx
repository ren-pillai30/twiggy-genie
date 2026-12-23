import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, it, vi } from 'vitest'
import type { CartView, OrderOut, OrderStatus } from '../api/types'
import { LanguageProvider } from '../i18n/LanguageProvider'
import { OrdersPage } from './OrdersPage'

const onCart = vi.fn<(cart: CartView) => void>()

afterEach(() => {
  cleanup()
  onCart.mockClear()
  vi.unstubAllGlobals()
})

function order(reference: string, status: OrderStatus): OrderOut {
  return {
    order_id: `${reference}-0000-4000-8000-000000000000`,
    restaurant_id: 'r1',
    restaurant_name: `Kitchen ${reference}`,
    items: [{ dish_id: 'd1', name: 'Dosa', unit_price: 120, quantity: 2, line_total: 240, diet_type: 'veg', is_jain: false }],
    subtotal: 240,
    total_amount: 240,
    status,
    status_history: [{ status: 'PLACED', at: '2026-01-01T10:00:00Z' }],
    placed_at: '2026-01-01T10:00:00Z',
    eta_minutes: 35,
    estimated_delivery_at: '2026-01-01T10:35:00Z',
    delivery_address: null,
    can_cancel: false,
  }
}

function show(respond: () => Response) {
  vi.stubGlobal('fetch', (url: string) =>
    Promise.resolve(String(url).includes('/events') ? new Response('', { status: 503 }) : respond()),
  )
  render(
    <MemoryRouter>
      <LanguageProvider>
        <OrdersPage token="token" onCart={onCart} />
      </LanguageProvider>
    </MemoryRouter>,
  )
}

const listed = (...orders: OrderOut[]) => () => Response.json({ orders })

async function rows(): Promise<HTMLElement[]> {
  await screen.findAllByText('View bill')
  return screen.getAllByText('View bill').map((button) => button.closest('li') as HTMLElement)
}

it('lists orders and opens the bill with its QR', async () => {
  show(listed(order('aaaaaaaa', 'PREPARING'), order('bbbbbbbb', 'DELIVERED')))
  const [first, second] = await rows()
  expect(within(first!).getByText('2 × Dosa')).toBeTruthy()
  expect(within(first!).getByText('Preparing')).toBeTruthy()
  expect(within(first!).getByText('Track')).toBeTruthy()
  expect(within(second!).queryByText('Track')).toBeNull()
  await userEvent.click(within(second!).getByText('View bill'))
  expect(within(second!).getByRole('link').getAttribute('href')).toBe('/pay/bbbbbbbb')
})

it('shows no QR for a cancelled order', async () => {
  show(listed(order('cccccccc', 'CANCELLED')))
  const [row] = await rows()
  expect(within(row!).queryByText('Track')).toBeNull()
  await userEvent.click(within(row!).getByText('View bill'))
  expect(within(row!).getByText('Order cancelled. Nothing to pay.')).toBeTruthy()
  expect(within(row!).queryByRole('link')).toBeNull()
})

it('tracks an order in place', async () => {
  show(listed(order('aaaaaaaa', 'PLACED')))
  const [row] = await rows()
  await userEvent.click(within(row!).getByText('Track'))
  expect(within(row!).getByText('Out For Delivery')).toBeTruthy()
})

it('offers a way back when there are no orders', async () => {
  show(listed())
  expect(await screen.findByText('No orders yet')).toBeTruthy()
  expect(screen.getAllByRole('link').map((link) => link.getAttribute('href'))).toEqual(['/', '/genie'])
})

it('can retry after a failed load', async () => {
  let healthy = false
  show(() => (healthy ? listed(order('aaaaaaaa', 'DELIVERED'))() : new Response('{}', { status: 500 })))
  const retry = await screen.findByText('Retry')
  healthy = true
  await userEvent.click(retry)
  expect(await rows()).toHaveLength(1)
})

const CART: CartView = {
  restaurant_id: 'r1',
  restaurant_name: 'Kitchen',
  items: [],
  item_count: 2,
  subtotal: 240,
  total_amount: 240,
  requires_high_value_ack: false,
}

function showWithReorder(respond: (replace: boolean) => Response) {
  const past = listed(order('aaaaaaaa', 'DELIVERED'))
  vi.stubGlobal('fetch', (url: string, init?: RequestInit) =>
    Promise.resolve(
      String(url).endsWith('/reorder') ? respond(String(init?.body).includes('"replace_cart":true')) : past(),
    ),
  )
  render(
    <MemoryRouter>
      <LanguageProvider>
        <OrdersPage token="token" onCart={onCart} />
      </LanguageProvider>
    </MemoryRouter>,
  )
}

it('reorders and names the items that were left out', async () => {
  const skipped = [{ dish_id: 'd1', name: 'Peanut Chikki', code: 'ALLERGEN_VIOLATION', message: 'x' }]
  showWithReorder(() => Response.json({ cart: CART, added_count: 1, skipped }))
  await userEvent.click(await screen.findByText('Reorder'))
  expect((await screen.findByRole('status')).textContent).toContain('Peanut Chikki (has something you’re allergic to)')
  expect(onCart).toHaveBeenCalledWith(CART)
})

it('explains a closed restaurant without touching the cart', async () => {
  showWithReorder(() =>
    Response.json({ code: 'RESTAURANT_CLOSED', message: 'x', details: { hours: '09:00-23:00' } }, { status: 409 }),
  )
  await userEvent.click(await screen.findByText('Reorder'))
  expect((await screen.findByRole('alert')).textContent).toBe(
    'Kitchen aaaaaaaa is closed right now, so nothing was added. Open 9:00 AM to 11:00 PM IST.',
  )
  expect(onCart).not.toHaveBeenCalled()
})

it('asks before replacing a cart from another restaurant', async () => {
  showWithReorder((replace) =>
    replace
      ? Response.json({ cart: CART, added_count: 1, skipped: [] })
      : Response.json({ code: 'RESTAURANT_CONFLICT', message: 'x' }, { status: 409 }),
  )
  await userEvent.click(await screen.findByText('Reorder'))
  expect(onCart).not.toHaveBeenCalled()
  await userEvent.click(await screen.findByText('Yes, start afresh'))
  expect(await screen.findByText('Added to your cart.', { exact: false })).toBeTruthy()
  expect(onCart).toHaveBeenCalledTimes(1)
})

it('shows the delivery note on the tracker and the bill', async () => {
  show(listed({ ...order('aaaaaaaa', 'PLACED'), delivery_instructions: 'Leave at door' }))
  const [row] = await rows()
  await userEvent.click(within(row!).getByText('Track'))
  expect(within(row!).getByText('Leave at door')).toBeTruthy()
  await userEvent.click(within(row!).getByText('View bill'))
  expect(within(row!).getByRole('region', { name: 'Bill' }).textContent).toContain('Delivery note: Leave at door')
})
