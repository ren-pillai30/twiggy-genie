import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, it } from 'vitest'
import type { OrderOut, OrderStatus } from '../api/types'
import App from '../App'
import { AuthProvider } from '../auth/AuthProvider'
import { LanguageProvider } from '../i18n/LanguageProvider'
import { OrderBill } from './OrderBill'

afterEach(cleanup)

function order(status: OrderStatus): OrderOut {
  return {
    order_id: '1a2b3c4d-0000-4000-8000-000000000000',
    restaurant_id: 'r1',
    restaurant_name: 'Kitchen',
    items: [{ dish_id: 'd1', name: 'Dosa', unit_price: 120, quantity: 2, line_total: 240, diet_type: 'veg', is_jain: false }],
    subtotal: 240,
    total_amount: 240,
    status,
    status_history: [],
    placed_at: '2026-01-01T10:00:00Z',
    eta_minutes: 35,
    estimated_delivery_at: '2026-01-01T10:35:00Z',
    delivery_address: '12 MG Road',
    can_cancel: false,
  }
}

it('shows an itemized bill with a QR for the test payment page', () => {
  render(<OrderBill order={order('PLACED')} />, { wrapper: LanguageProvider })
  expect(screen.getByText('#1a2b3c4d')).toBeTruthy()
  expect(screen.getByText('2 × ₹120')).toBeTruthy()
  expect(screen.getAllByText('₹240')).toHaveLength(3)
  const link = screen.getByRole('link')
  expect(link.getAttribute('href')).toBe('/pay/1a2b3c4d')
  expect(link.querySelector('svg')).not.toBeNull()
})

it('removes the QR once the order is cancelled', () => {
  render(<OrderBill order={order('CANCELLED')} />, { wrapper: LanguageProvider })
  expect(screen.queryByRole('link')).toBeNull()
})

it('opens the test payment page without signing in', async () => {
  render(
    <MemoryRouter initialEntries={['/pay/1a2b3c4d']}>
      <LanguageProvider>
        <AuthProvider>
          <App />
        </AuthProvider>
      </LanguageProvider>
    </MemoryRouter>,
  )
  expect((await screen.findByRole('heading')).textContent).toBe('This is a test to pay using UPI')
  expect(screen.getByText(/#1a2b3c4d/)).toBeTruthy()
})
