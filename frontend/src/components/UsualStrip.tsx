import { useCallback } from 'react'
import { Link } from 'react-router'
import { api } from '../api/endpoints'
import type { CartView } from '../api/types'
import { useLoaded } from '../hooks/useLoaded'
import { useReorder } from '../hooks/useReorder'
import { useLanguage } from '../i18n/context'
import { ReorderConflict, ReorderNotice } from './Reorder'
import { Button } from './ui'

interface UsualStripProps {
  token: string
  city: string | null
  onCart: (cart: CartView) => void
}

export function UsualStrip({ token, city, onCart }: UsualStripProps) {
  const { strings } = useLanguage()
  const load = useCallback((signal: AbortSignal) => api.usualOrders(token, signal), [token])
  const usuals = useLoaded(city ?? '', load)?.usuals ?? []
  const controls = useReorder(token, onCart)

  if (usuals.length === 0) {
    return null
  }
  return (
    <section aria-label={strings.yourUsual} className="animate-rise mt-5">
      <h2 className="text-lg font-extrabold tracking-tight text-ink-strong">{strings.yourUsual}</h2>
      <ul className="scrollbar-none -mx-4 mt-2.5 flex gap-3 overflow-x-auto px-4 pb-1 sm:mx-0 sm:px-0">
        {usuals.map((usual) => (
          <li
            key={usual.order_id}
            className="flex w-[320px] max-w-[85vw] shrink-0 items-center gap-3 rounded-2xl border border-line bg-canvas p-3.5 shadow-[var(--shadow-card)]"
          >
            <Link to={`/restaurants/${encodeURIComponent(usual.restaurant_id)}`} className="min-w-0 flex-1">
              <span className="block truncate text-[15px] font-bold text-ink-strong">{usual.restaurant_name}</span>
              <span className="block truncate text-[13px] text-muted">
                {usual.items.map((item) => `${item.quantity} × ${item.name}`).join(', ')}
              </span>
              <span className="block text-xs text-muted tabular-nums">
                {usual.order_count === 1
                  ? strings.orderedOnce
                  : strings.orderedTimes.replace('{count}', String(usual.order_count))}
              </span>
            </Link>
            <Button
              className="px-3"
              disabled={controls.pendingId !== null}
              aria-label={`${strings.reorder} ${usual.restaurant_name}`}
              onClick={() => void controls.reorder(usual)}
            >
              {controls.pendingId === usual.order_id ? strings.reordering : strings.reorder}
            </Button>
          </li>
        ))}
      </ul>
      {controls.outcome && (
        <div className="mt-2.5">
          <ReorderNotice outcome={controls.outcome} />
        </div>
      )}
      <ReorderConflict controls={controls} />
    </section>
  )
}
