import type { OrderStatus } from './api/types'

export const ORDER_FLOW: readonly OrderStatus[] = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED']

export function routeStep(status: OrderStatus, reached: readonly OrderStatus[]): number {
  if (status !== 'CANCELLED') {
    return ORDER_FLOW.indexOf(status)
  }
  return Math.max(0, ...reached.map((step) => ORDER_FLOW.indexOf(step)))
}
