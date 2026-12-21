import { api } from '../api/endpoints'
import type { OrderOut, OrderStatus, TokenUsage } from '../api/types'
import { clock, compactJson, rupees, statusLabel } from '../format'
import { useOrderEvents } from '../hooks/useOrderEvents'
import { useLanguage } from '../i18n/context'
import type { TraceEntry } from '../state/genie'
import { Button, Eyebrow, PaneHeader } from './ui'

const FLOW: OrderStatus[] = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED']

function TraceRow({ entry }: { entry: TraceEntry }) {
  const marker = entry.status === 'running' ? '◌' : entry.status === 'ok' ? '●' : '✕'
  return (
    <li className="space-y-1 py-3">
      <div className="flex items-baseline justify-between gap-2">
        <span className="font-mono text-sm">
          <span aria-hidden="true" className={entry.status === 'running' ? 'animate-pulse' : ''}>
            {marker}
          </span>{' '}
          {entry.name}
        </span>
        <span className="font-mono text-[11px] text-faint">
          {entry.durationMs === null ? '…' : `${entry.durationMs} ms`}
        </span>
      </div>
      <p className="break-all font-mono text-[11px] text-faint">{compactJson(entry.args)}</p>
      {entry.status === 'error' && (
        <p className="font-mono text-[11px] text-paper">
          {entry.code}
          {entry.message ? ` — ${entry.message}` : ''}
        </p>
      )}
    </li>
  )
}

function OrderTracker({ token, initial }: { token: string; initial: OrderOut }) {
  const { strings } = useLanguage()
  const { order: current, live } = useOrderEvents(token, initial)
  const reached = new Map(current.status_history.map((event) => [event.status, event.at]))

  const cancel = async () => {
    try {
      await api.cancelOrder(token, current.order_id)
    } catch {
      return
    }
  }

  return (
    <div className="space-y-3">
      <div className="flex items-baseline justify-between">
        <p className="font-serif text-lg italic">{current.restaurant_name}</p>
        <span className="font-mono text-[11px] uppercase tracking-widest text-faint">
          {live ? '● live' : statusLabel(current.status)}
        </span>
      </div>
      <ol className="space-y-2">
        {(current.status === 'CANCELLED' ? [...FLOW.filter((step) => reached.has(step)), 'CANCELLED' as const] : FLOW).map(
          (step) => {
            const at = reached.get(step)
            return (
              <li key={step} className={`flex items-center gap-3 text-sm ${at ? 'text-paper' : 'text-faint'}`}>
                <span aria-hidden="true" className={`h-2 w-2 ${at ? 'bg-paper' : 'border border-strong'}`} />
                <span className="flex-1">{statusLabel(step)}</span>
                <span className="font-mono text-[11px]">{at ? clock(at) : ''}</span>
              </li>
            )
          },
        )}
      </ol>
      <p className="font-mono text-xs text-dim">
        #{current.order_id.slice(0, 8)} · {rupees(current.total_amount)} · ETA {clock(current.estimated_delivery_at)}
      </p>
      {current.can_cancel && (
        <Button variant="outline" onClick={() => void cancel()}>
          {strings.cancelOrder}
        </Button>
      )}
    </div>
  )
}

interface TracePaneProps {
  token: string
  trace: TraceEntry[]
  order: OrderOut | null
  usage: TokenUsage
}

export function TracePane({ token, trace, order, usage }: TracePaneProps) {
  const { strings } = useLanguage()
  return (
    <section className="flex min-h-0 flex-col" aria-label={strings.trace}>
      <PaneHeader
        index="03"
        title={strings.trace}
        aside={
          <span className="font-mono text-[11px] text-faint">
            {usage.prompt_tokens + usage.output_tokens} tok
          </span>
        }
      />
      <div className="flex-1 overflow-y-auto">
        <div className="border-b border-line px-5 py-4">
          <Eyebrow>{strings.tracker}</Eyebrow>
          <div className="mt-3">
            {order ? (
              <OrderTracker key={order.order_id} token={token} initial={order} />
            ) : (
              <p className="text-sm text-dim">{strings.trackerEmpty}</p>
            )}
          </div>
        </div>
        <div className="px-5 py-4">
          {trace.length === 0 ? (
            <p className="text-sm text-dim">{strings.traceEmpty}</p>
          ) : (
            <ol className="divide-y divide-line">
              {[...trace].reverse().map((entry, index) => (
                <TraceRow key={`${entry.id}-${trace.length - index}`} entry={entry} />
              ))}
            </ol>
          )}
        </div>
      </div>
    </section>
  )
}
