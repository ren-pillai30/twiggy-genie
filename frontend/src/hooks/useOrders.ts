import { useCallback, useEffect, useState } from 'react'
import { api } from '../api/endpoints'
import type { OrderOut } from '../api/types'
import { isInProgress } from '../format'

const REFRESH_MS = 15_000

export interface OrdersState {
  orders: OrderOut[] | null
  failed: boolean
  retry: () => void
  update: (order: OrderOut) => void
}

export function useOrders(token: string): OrdersState {
  const [orders, setOrders] = useState<OrderOut[] | null>(null)
  const [failed, setFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const active = orders?.some((order) => isInProgress(order.status)) ?? false

  useEffect(() => {
    const abort = new AbortController()
    api
      .orders(token, abort.signal)
      .then((response) => setOrders(response.orders))
      .catch(() => {
        if (!abort.signal.aborted) {
          setFailed(true)
        }
      })
    return () => abort.abort()
  }, [token, attempt])

  useEffect(() => {
    if (!active) {
      return
    }
    const timer = window.setInterval(() => {
      if (!document.hidden) {
        setAttempt((current) => current + 1)
      }
    }, REFRESH_MS)
    return () => window.clearInterval(timer)
  }, [active])

  const retry = useCallback(() => {
    setFailed(false)
    setAttempt((current) => current + 1)
  }, [])

  const update = useCallback(
    (order: OrderOut) =>
      setOrders((current) => current?.map((item) => (item.order_id === order.order_id ? order : item)) ?? null),
    [],
  )

  return { orders, failed: failed && orders === null, retry, update }
}
