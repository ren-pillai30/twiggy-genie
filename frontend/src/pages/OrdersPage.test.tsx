import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, it, vi } from 'vitest'
import type { OrderOut, OrderStatus } from '../api/types'
import { LanguageProvider } from '../i18n/LanguageProvider'
import { OrdersPage } from './OrdersPage'

afterEach(() => {
  cleanup()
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
        <OrdersPage token="token" />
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
