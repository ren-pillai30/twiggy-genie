import { useRef, useState } from 'react'
import { ApiError } from '../api/client'
import { api } from '../api/endpoints'
import type { CartView, SkippedItem } from '../api/types'

const CONFLICT = 'RESTAURANT_CONFLICT'

export interface ReorderTarget {
  order_id: string
  restaurant_name: string
}

export interface ReorderOutcome {
  target: ReorderTarget
  addedCount: number
  skipped: SkippedItem[]
  error: ApiError | null
}

export interface ReorderControls {
  pendingId: string | null
  outcome: ReorderOutcome | null
  conflict: ReorderTarget | null
  reorder: (target: ReorderTarget, replaceCart?: boolean) => Promise<void>
  dismissConflict: () => void
}

export function useReorder(token: string, onCart: (cart: CartView) => void): ReorderControls {
  const [pendingId, setPendingId] = useState<string | null>(null)
  const [outcome, setOutcome] = useState<ReorderOutcome | null>(null)
  const [conflict, setConflict] = useState<ReorderTarget | null>(null)
  const busy = useRef(false)

  const reorder = async (target: ReorderTarget, replaceCart = false) => {
    if (busy.current) {
      return
    }
    busy.current = true
    setPendingId(target.order_id)
    setOutcome(null)
    try {
      const result = await api.reorder(token, target.order_id, replaceCart)
      if (result.added_count > 0) {
        onCart(result.cart)
      }
      setOutcome({ target, addedCount: result.added_count, skipped: result.skipped, error: null })
      setConflict(null)
    } catch (caught) {
      if (caught instanceof ApiError && caught.code === CONFLICT) {
        setConflict(target)
      } else {
        const error = caught instanceof ApiError ? caught : new ApiError(0, 'NETWORK', '', null)
        setOutcome({ target, addedCount: 0, skipped: [], error })
        setConflict(null)
      }
    } finally {
      busy.current = false
      setPendingId(null)
    }
  }

  return { pendingId, outcome, conflict, reorder, dismissConflict: () => setConflict(null) }
}
