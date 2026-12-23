import { useState } from 'react'
import { Link } from 'react-router'
import type { CartView, OrderOut, OrderStatus } from '../api/types'
import { BouncingDotsLoader } from '../components/BouncingDotsLoader'
import { ICONS } from '../components/icons'
import { OrderBill } from '../components/OrderBill'
import { ReorderConflict, ReorderNotice } from '../components/Reorder'
import { OrderTracker, type StatusListener } from '../components/TracePane'
import { Button, Icon, Notice } from '../components/ui'
import { dateTime, isInProgress, rupees, statusLabel } from '../format'
import { useOrders } from '../hooks/useOrders'
import { useReorder, type ReorderControls } from '../hooks/useReorder'
import { useLanguage } from '../i18n/context'
import { orderReference } from '../payment'

type Panel = 'bill' | 'track'

const LINK = 'rounded-xl px-5 py-2.5 text-sm font-bold'

function statusTone(status: OrderStatus): string {
  if (status === 'CANCELLED') {
    return 'bg-alert-soft text-alert'
  }
  return status === 'DELIVERED' ? 'bg-veg-soft text-veg' : 'bg-brand-soft text-brand-deep'
}

interface OrderRowProps {
  token: string
  order: OrderOut
  panel: Panel | null
  onPanel: (panel: Panel | null) => void
  onStatus: StatusListener
  reordering: ReorderControls
}

function OrderRow({ token, order, panel, onPanel, onStatus, reordering }: OrderRowProps) {
  const { strings } = useLanguage()
  const { pendingId, outcome, reorder } = reordering
  const toggle = (next: Panel) => onPanel(panel === next ? null : next)
  return (
    <li className="overflow-hidden rounded-2xl border border-line bg-canvas shadow-[var(--shadow-card)]">
      <button
        type="button"
        aria-expanded={panel === 'bill'}
        onClick={() => toggle('bill')}
        className="block w-full px-4 pt-4 text-left sm:px-5"
      >
        <span className="flex items-start justify-between gap-3">
          <span className="min-w-0">
            <span className="block break-words text-base font-bold text-ink-strong">{order.restaurant_name}</span>
            <span className="block text-xs text-muted tabular-nums">
              #{orderReference(order.order_id)} · {dateTime(order.placed_at)}
            </span>
          </span>
          <span
            className={`shrink-0 rounded-full px-2.5 py-1 text-[11px] font-bold uppercase tracking-wide ${statusTone(order.status)}`}
          >
            {statusLabel(order.status)}
          </span>
        </span>
        <span className="mt-3 line-clamp-2 break-words text-sm text-muted">
          {order.items.map((item) => `${item.quantity} × ${item.name}`).join(', ')}
        </span>
      </button>
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 pb-4 pt-3 sm:px-5">
        <span className="text-base font-extrabold text-ink-strong tabular-nums">{rupees(order.total_amount)}</span>
        <span className="flex flex-wrap gap-2">
          <Button variant="outline" disabled={pendingId !== null} onClick={() => void reorder(order)}>
            {pendingId === order.order_id ? strings.reordering : strings.reorder}
          </Button>
          <Button variant="outline" onClick={() => toggle('bill')}>
            {panel === 'bill' ? strings.hideBill : strings.viewBill}
          </Button>
          {(isInProgress(order.status) || panel === 'track') && (
            <Button onClick={() => toggle('track')}>{panel === 'track' ? strings.hideTracking : strings.track}</Button>
          )}
        </span>
      </div>
      {outcome?.target.order_id === order.order_id && (
        <div className="px-4 pb-4 sm:px-5">
          <ReorderNotice outcome={outcome} />
        </div>
      )}
      {panel && (
        <div className="border-t border-line bg-strip p-3 sm:p-5">
          {panel === 'bill' ? (
            <OrderBill order={order} token={token} wide />
          ) : (
            <div className="rounded-2xl border border-line bg-canvas p-5">
              <OrderTracker token={token} initial={order} onStatus={onStatus} />
            </div>
          )}
        </div>
      )}
    </li>
  )
}

function EmptyOrders() {
  const { strings } = useLanguage()
  return (
    <div className="flex flex-col items-center rounded-2xl border border-line bg-canvas px-6 py-14 text-center shadow-[var(--shadow-card)]">
      <span className="flex h-16 w-16 items-center justify-center rounded-full bg-strip text-faint">
        <Icon path={ICONS.orders} className="h-8 w-8" />
      </span>
      <p className="mt-5 text-lg font-bold text-ink-strong">{strings.noOrders}</p>
      <p className="mt-1 text-sm text-muted">{strings.noOrdersHint}</p>
      <div className="mt-5 flex flex-wrap justify-center gap-3">
        <Link to="/" className={`${LINK} bg-brand text-white hover:bg-brand-deep`}>
          {strings.explore}
        </Link>
        <Link to="/genie" className={`${LINK} border border-edge text-ink hover:border-ink`}>
          {strings.askGenie}
        </Link>
      </div>
    </div>
  )
}

export function OrdersPage({ token, onCart }: { token: string; onCart: (cart: CartView) => void }) {
  const { strings } = useLanguage()
  const { orders, failed, retry, update } = useOrders(token)
  const reordering = useReorder(token, onCart)
  const [open, setOpen] = useState<{ id: string; panel: Panel } | null>(null)
  return (
    <div className="mx-auto max-w-[800px] px-4 py-4 sm:px-6 sm:py-5">
      <h1 className="text-2xl font-extrabold tracking-tight text-ink-strong">{strings.pastOrders}</h1>
      <div className="mt-4">
        {failed ? (
          <div className="space-y-3">
            <Notice tone="error">{strings.loadFailed}</Notice>
            <Button variant="outline" onClick={retry}>
              {strings.retry}
            </Button>
          </div>
        ) : orders === null ? (
          <BouncingDotsLoader className="px-6 py-16" />
        ) : orders.length === 0 ? (
          <EmptyOrders />
        ) : (
          <ul className="space-y-4">
            {orders.map((order) => (
              <OrderRow
                key={order.order_id}
                token={token}
                order={order}
                panel={open?.id === order.order_id ? open.panel : null}
                onPanel={(panel) => setOpen(panel && { id: order.order_id, panel })}
                onStatus={update}
                reordering={reordering}
              />
            ))}
          </ul>
        )}
      </div>
      <ReorderConflict controls={reordering} />
    </div>
  )
}
