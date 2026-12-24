import { useCallback, useEffect, useReducer, useRef } from 'react'
import { ApiError } from '../api/client'
import { api } from '../api/endpoints'
import type { CartView, OrderOut, PreviewOrderResponse, ToolResultPayload } from '../api/types'
import { useLanguage } from '../i18n/context'
import { genieReducer, initialGenieState, type ChatEntry, type GenieState } from '../state/genie'

const MAX_MESSAGE_CHARS = 1000
const REFUSED_STATUSES = new Set([429, 503])
const STALE_PREVIEW_CODES = new Set([
  'CART_CHANGED',
  'CART_EMPTY',
  'CONFIRMATION_EXPIRED',
  'CONFIRMATION_USED',
  'CONFIRMATION_NOT_FOUND',
  'RESTAURANT_CLOSED',
])

export interface GenieControls {
  state: GenieState
  send: (message: string) => Promise<void>
  retry: (notice: ChatEntry) => Promise<void>
  stop: () => void
  refreshCart: () => Promise<void>
  setCart: (cart: CartView) => void
  requestPreview: () => Promise<PreviewOrderResponse | null>
  dismissPreview: () => void
  confirmOrder: (preview: PreviewOrderResponse, highValueAccepted: boolean, key: string, note: string) => Promise<boolean>
  setOrder: (order: OrderOut) => void
  report: (error: unknown) => void
  announce: (text: string) => void
}

function describe(error: unknown, connectionLost: string): string {
  if (error instanceof ApiError) {
    return error.message
  }
  if (error instanceof DOMException && error.name === 'AbortError') {
    return 'Stopped.'
  }
  return error instanceof TypeError ? connectionLost : 'Something went wrong. Please try again.'
}

export function useGenie(token: string, onToolResult?: (result: ToolResultPayload) => void): GenieControls {
  const [state, dispatch] = useReducer(genieReducer, initialGenieState)
  const { language, strings } = useLanguage()
  const connectionLost = useRef(strings.connectionLost)
  const controller = useRef<AbortController | null>(null)
  const sessionRef = useRef<string | null>(null)
  const toolResultRef = useRef(onToolResult)

  useEffect(() => {
    toolResultRef.current = onToolResult
  })

  useEffect(() => {
    sessionRef.current = state.sessionId
  }, [state.sessionId])

  useEffect(() => {
    connectionLost.current = strings.connectionLost
  }, [strings.connectionLost])

  const report = useCallback((error: unknown) => {
    dispatch({ type: 'notice', id: crypto.randomUUID(), text: describe(error, connectionLost.current), tone: 'error' })
  }, [])

  const announce = useCallback((text: string) => {
    dispatch({ type: 'notice', id: crypto.randomUUID(), text, tone: 'normal' })
  }, [])

  const refreshCart = useCallback(async () => {
    try {
      dispatch({ type: 'cart_loaded', cart: await api.cart(token) })
    } catch (error) {
      dispatch({ type: 'cart_failed' })
      report(error)
    }
  }, [token, report])

  useEffect(() => {
    void refreshCart()
    return () => controller.current?.abort()
  }, [refreshCart])

  const deliver = useCallback(
    async (message: string, noticeId: string | null) => {
      const text = message.trim().slice(0, MAX_MESSAGE_CHARS)
      if (!text || controller.current) {
        return
      }
      const abort = new AbortController()
      controller.current = abort
      const replyId = crypto.randomUUID()
      dispatch(
        noticeId === null
          ? { type: 'user_message', id: crypto.randomUUID(), replyId, text }
          : { type: 'retry_message', noticeId, replyId },
      )
      try {
        await api.chat(token, text, sessionRef.current, language, abort.signal, (event) => {
          dispatch({ type: 'stream_event', event, at: performance.now() })
          if (event.type === 'tool_result') {
            toolResultRef.current?.(event.data)
          }
        })
      } catch (error) {
        if (!(error instanceof DOMException && error.name === 'AbortError')) {
          const refused = error instanceof ApiError && REFUSED_STATUSES.has(error.status)
          dispatch({
            type: 'notice',
            id: crypto.randomUUID(),
            text: describe(error, connectionLost.current),
            tone: 'error',
            ...(refused ? { retryText: text } : {}),
          })
        }
      } finally {
        controller.current = null
        dispatch({ type: 'stream_end' })
        void refreshCart()
      }
    },
    [token, language, refreshCart],
  )

  const send = useCallback((message: string) => deliver(message, null), [deliver])
  const retry = useCallback(
    async (notice: ChatEntry) => {
      if (notice.retryText !== undefined) {
        await deliver(notice.retryText, notice.id)
      }
    },
    [deliver],
  )

  const stop = useCallback(() => controller.current?.abort(), [])

  const requestPreview = useCallback(async () => {
    try {
      const preview = await api.preview(token)
      dispatch({ type: 'preview_loaded', preview })
      return preview
    } catch (error) {
      report(error)
      return null
    }
  }, [token, report])

  const confirmOrder = useCallback(
    async (preview: PreviewOrderResponse, highValueAccepted: boolean, key: string, note: string) => {
      try {
        const order = await api.placeOrder(token, preview.confirmation_id, highValueAccepted, key, note)
        dispatch({ type: 'order_confirmed', order })
        dispatch({
          type: 'notice',
          id: crypto.randomUUID(),
          text: `Order placed with ${order.restaurant_name}. ETA ${order.eta_minutes} min.`,
          tone: 'normal',
        })
        return true
      } catch (error) {
        if (error instanceof ApiError && STALE_PREVIEW_CODES.has(error.code)) {
          dispatch({ type: 'preview_cleared' })
        }
        report(error)
        return false
      } finally {
        await refreshCart()
      }
    },
    [token, report, refreshCart],
  )

  const setCart = useCallback((cart: CartView) => dispatch({ type: 'cart_loaded', cart }), [])
  const dismissPreview = useCallback(() => dispatch({ type: 'preview_cleared' }), [])
  const setOrder = useCallback((order: OrderOut) => dispatch({ type: 'order_set', order }), [])

  return {
    state,
    send,
    retry,
    stop,
    refreshCart,
    setCart,
    requestPreview,
    dismissPreview,
    confirmOrder,
    setOrder,
    report,
    announce,
  }
}
