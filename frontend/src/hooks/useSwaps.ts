import { useEffect, useRef, useState } from 'react'
import { ApiError } from '../api/client'
import { api } from '../api/endpoints'
import type { CartLine, CartView, SwapKind } from '../api/types'
import { useLanguage } from '../i18n/context'

interface SwapNote {
  dishId: string
  text: string
  failed: boolean
}

export interface SwapControls {
  kindsFor: (dishId: string) => SwapKind[]
  note: SwapNote | null
  pending: boolean
  swap: (line: CartLine, kind: SwapKind) => Promise<void>
}

export function useSwaps(token: string, cart: CartView | null, onCart: (cart: CartView) => void): SwapControls {
  const { strings } = useLanguage()
  const [kinds, setKinds] = useState<ReadonlyMap<string, SwapKind[]>>(new Map())
  const [note, setNote] = useState<SwapNote | null>(null)
  const [pending, setPending] = useState(false)
  const busy = useRef(false)
  const dishKey = (cart?.items ?? []).map((item) => item.dish_id).join(',')

  useEffect(() => {
    if (!dishKey) {
      return
    }
    const abort = new AbortController()
    api
      .swapOptions(token, abort.signal)
      .then((response) => setKinds(new Map(response.options.map((option) => [option.dish_id, option.kinds]))))
      .catch(() => undefined)
    return () => abort.abort()
  }, [token, dishKey])

  const swap = async (line: CartLine, kind: SwapKind) => {
    if (busy.current) {
      return
    }
    busy.current = true
    setPending(true)
    setNote(null)
    try {
      const { cart: next, replacement } = await api.swapItem(token, line.dish_id, kind)
      if (replacement) {
        onCart(next)
        const text = strings.swapDone.replace('{from}', () => line.name).replace('{to}', () => replacement.name)
        setNote({ dishId: replacement.dish_id, text, failed: false })
      } else {
        setNote({ dishId: line.dish_id, text: strings.swapNone[kind], failed: true })
      }
    } catch (error) {
      setNote({
        dishId: line.dish_id,
        text: error instanceof ApiError ? error.message : strings.loadFailed,
        failed: true,
      })
    } finally {
      busy.current = false
      setPending(false)
    }
  }

  return { kindsFor: (dishId) => kinds.get(dishId) ?? [], note, pending, swap }
}
