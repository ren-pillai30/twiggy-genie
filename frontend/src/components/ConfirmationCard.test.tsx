import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { PreviewOrderResponse } from '../api/types'
import { LanguageProvider } from '../i18n/LanguageProvider'
import { ConfirmationCard } from './ConfirmationCard'

afterEach(cleanup)

function preview(total: number, highValue: boolean): PreviewOrderResponse {
  return {
    confirmation_id: 'c1',
    expires_at: '2026-01-01T10:00:00Z',
    restaurant_id: 'r1',
    restaurant_name: 'Kitchen',
    items: [{ dish_id: 'd1', name: 'Feast', unit_price: total, quantity: 1, line_total: total, diet_type: 'veg', is_jain: false }],
    subtotal: total,
    total_amount: total,
    eta_minutes: 35,
    delivery_address: '12 MG Road',
    requires_high_value_ack: highValue,
    warning: highValue ? 'High value' : null,
  }
}

function renderCard(data: PreviewOrderResponse) {
  const onConfirm = vi.fn((_accepted: boolean, _key: string) => Promise.resolve())
  render(
    <LanguageProvider>
      <ConfirmationCard preview={data} onConfirm={onConfirm} onDismiss={() => undefined} />
    </LanguageProvider>,
  )
  return onConfirm
}

describe('ConfirmationCard', () => {
  it('shows itemized total and ETA and confirms normal orders directly', async () => {
    const onConfirm = renderCard(preview(500, false))
    expect(screen.getByText('Feast')).toBeTruthy()
    expect(screen.getByText('12 MG Road')).toBeTruthy()
    expect(screen.getByText(/35/)).toBeTruthy()
    expect(screen.queryByRole('alert')).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'Place order' }))
    expect(onConfirm).toHaveBeenCalledWith(false, expect.any(String))
  })

  it('requires the high-value checkbox before confirming', async () => {
    const onConfirm = renderCard(preview(2500, true))
    const place = screen.getByRole('button', { name: 'Place order' })
    expect(screen.getByRole('alert').textContent).toContain('high-value')
    expect((place as HTMLButtonElement).disabled).toBe(true)
    await userEvent.click(place)
    expect(onConfirm).not.toHaveBeenCalled()
    await userEvent.click(screen.getByRole('checkbox'))
    expect((place as HTMLButtonElement).disabled).toBe(false)
    await userEvent.click(place)
    expect(onConfirm).toHaveBeenCalledWith(true, expect.any(String))
  })

  it('reuses one idempotency key across retries', async () => {
    const onConfirm = renderCard(preview(500, false))
    const place = screen.getByRole('button', { name: 'Place order' })
    await userEvent.click(place)
    await userEvent.click(place)
    const keys = onConfirm.mock.calls.map((call) => call[1])
    expect(new Set(keys).size).toBe(1)
  })
})
