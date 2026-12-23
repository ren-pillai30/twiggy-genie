import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'
import type { OrderStatus } from '../api/types'
import { LanguageProvider } from '../i18n/LanguageProvider'
import { RouteLine } from './RouteLine'

afterEach(cleanup)

const show = (status: OrderStatus, reached: OrderStatus[]) => {
  const { container } = render(<RouteLine status={status} reached={reached} />, { wrapper: LanguageProvider })
  return { image: screen.getByRole('img'), riding: container.querySelector('.route-ride') !== null }
}

it.each<[OrderStatus, string, boolean]>([
  ['PLACED', '0', true],
  ['ACCEPTED', '0.25', true],
  ['PREPARING', '0.5', true],
  ['OUT_FOR_DELIVERY', '0.75', true],
  ['DELIVERED', '1', false],
])('puts the rider at the right stop when %s', (status, progress, moving) => {
  const { image, riding } = show(status, [status])
  expect(image.getAttribute('data-progress')).toBe(progress)
  expect(riding).toBe(moving)
})

it('stops and greys out the route where the order was cancelled', () => {
  const { image, riding } = show('CANCELLED', ['PLACED', 'ACCEPTED', 'CANCELLED'])
  expect(image.getAttribute('data-progress')).toBe('0.25')
  expect(image.getAttribute('aria-label')).toBe('Delivery route stopped: Cancelled')
  expect(image.getAttribute('class')).toContain('text-faint')
  expect(riding).toBe(false)
})
