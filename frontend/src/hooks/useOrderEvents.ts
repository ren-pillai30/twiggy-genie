import { useEffect, useState } from 'react'
import { api } from '../api/endpoints'
import type { OrderOut } from '../api/types'

export interface OrderTracking {
  order: OrderOut
  live: boolean
}

export function useOrderEvents(token: string, initial: OrderOut): OrderTracking {
  const [order, setOrder] = useState<OrderOut>(initial)
  const [live, setLive] = useState(false)
  const orderId = initial.order_id

  useEffect(() => {
    const abort = new AbortController()
    api
      .orderEvents(token, orderId, abort.signal, (event) => {
        if (event.type === 'status') {
          setLive(true)
          setOrder(event.data.order)
        }
      })
      .catch(() => undefined)
      .finally(() => {
        if (!abort.signal.aborted) {
          setLive(false)
        }
      })
    return () => abort.abort()
  }, [token, orderId])

  return { order, live }
}
