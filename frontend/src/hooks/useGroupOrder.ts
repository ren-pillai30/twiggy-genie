import { useCallback, useEffect, useState } from 'react'
import { api } from '../api/endpoints'
import type { CartView, GroupOrder, OrderOut } from '../api/types'

const POLL_MS = 5000

export interface GroupOrderControls {
  group: GroupOrder | null
  shareUrl: string
  placed: OrderOut | null
  start: (restaurantId: string) => Promise<void>
  checkout: () => Promise<void>
  show: (group: GroupOrder, checkedOutNow: boolean) => void
}

export function useGroupOrder(
  token: string,
  order: OrderOut | null,
  onCart: (cart: CartView) => void,
  onError: (error: unknown) => void,
): GroupOrderControls {
  const [group, setGroup] = useState<GroupOrder | null>(null)
  const [orderBefore, setOrderBefore] = useState<string | null>(null)
  const shareUrl = group ? `${window.location.origin}/g/${encodeURIComponent(group.share_code)}` : ''
  const groupId = group?.id ?? null
  const placed =
    group?.status === 'CHECKED_OUT' && order?.restaurant_id === group.restaurant_id && order.order_id !== orderBefore
      ? order
      : null
  const open = group?.status === 'OPEN'

  useEffect(() => {
    if (!groupId || !open) {
      return
    }
    const timer = window.setInterval(() => {
      api
        .group(token, groupId)
        .then(setGroup)
        .catch(onError)
    }, POLL_MS)
    return () => window.clearInterval(timer)
  }, [groupId, open, token, onError])

  const start = useCallback(
    async (restaurantId: string) => {
      try {
        setGroup(await api.createGroup(token, restaurantId))
      } catch (error) {
        onError(error)
      }
    },
    [token, onError],
  )

  const checkout = useCallback(async () => {
    if (!group) {
      return
    }
    try {
      onCart(await api.checkoutGroup(token, group.id))
      setOrderBefore(order?.order_id ?? null)
      setGroup({ ...group, status: 'CHECKED_OUT' })
    } catch (error) {
      onError(error)
    }
  }, [group, order, token, onCart, onError])

  const show = useCallback(
    (next: GroupOrder, checkedOutNow: boolean) => {
      if (checkedOutNow) {
        setOrderBefore(order?.order_id ?? null)
      }
      setGroup(next)
    },
    [order],
  )

  return { group, shareUrl, placed, start, checkout, show }
}
