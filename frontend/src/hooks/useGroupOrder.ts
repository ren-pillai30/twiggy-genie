import { useCallback, useEffect, useState } from 'react'
import { api } from '../api/endpoints'
import type { CartView, GroupOrder } from '../api/types'

const POLL_MS = 5000

export interface GroupOrderControls {
  group: GroupOrder | null
  shareUrl: string
  start: (restaurantId: string) => Promise<void>
  checkout: () => Promise<void>
}

export function useGroupOrder(
  token: string,
  onCart: (cart: CartView) => void,
  onError: (error: unknown) => void,
): GroupOrderControls {
  const [group, setGroup] = useState<GroupOrder | null>(null)
  const shareUrl = group ? `${window.location.origin}/g/${encodeURIComponent(group.share_code)}` : ''
  const groupId = group?.id ?? null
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
      setGroup({ ...group, status: 'CHECKED_OUT' })
    } catch (error) {
      onError(error)
    }
  }, [group, token, onCart, onError])

  return { group, shareUrl, start, checkout }
}
