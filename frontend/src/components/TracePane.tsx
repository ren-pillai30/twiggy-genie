import { useEffect } from 'react'
import { api } from '../api/endpoints'
import type { OrderOut, OrderStatus, TokenUsage } from '../api/types'
import { clock, compactJson, rupees, statusLabel } from '../format'
import { useOrderEvents } from '../hooks/useOrderEvents'
import { useLanguage } from '../i18n/context'
import { ORDER_FLOW } from '../orderRoute'
import type { TraceEntry } from '../state/genie'
import { DeliveryNote } from './DeliveryNoteField'
import { OrderBill } from './OrderBill'
import { RouteLine } from './RouteLine'
import { StageLabel } from './StageLabel'
import { Button, SectionTitle } from './ui'

const COUNT = new Intl.NumberFormat('en-IN')

const STATUS_DOT: Record<TraceEntry['status'], string> = {
  running: 'animate-pulse bg-brand',
  ok: 'bg-veg',
  error: 'bg-alert',
}

function TraceRow({ entry }: { entry: TraceEntry }) {
  return (
    <li className="animate-rise space-y-1 py-3">
      <div className="flex items-center justify-between gap-2">
        <span className="flex items-center gap-2 text-sm font-semibold text-ink">
          <span aria-hidden="true" className={`h-2 w-2 rounded-full ${STATUS_DOT[entry.status]}`} />
          <span className={`font-mono ${entry.status === 'running' ? 'animate-status' : ''}`}>{entry.name}</span>
          <span className="sr-only">{entry.status}</span>
        </span>
        <span className="text-[11px] font-medium text-faint tabular-nums">
          {entry.durationMs === null ? '…' : `${entry.durationMs} ms`}
        </span>
      </div>
      <p className="break-all rounded-lg bg-strip px-2 py-1.5 font-mono text-[11px] text-muted">
        {compactJson(entry.args)}
      </p>
      {entry.status === 'error' && (
        <p className="text-[12px] font-semibold text-alert">
          {entry.code}
          {entry.message ? ` — ${entry.message}` : ''}
        </p>
      )}
    </li>
  )
}

function TokenCount({ label, usage }: { label: string; usage: TokenUsage }) {
  const { strings } = useLanguage()
  return (
    <div className="flex flex-wrap justify-between gap-x-3">
      <dt>{label}</dt>
      <dd className="font-bold text-ink">
        {COUNT.format(usage.prompt_tokens)} {strings.tokensIn} / {COUNT.format(usage.output_tokens)} {strings.tokensOut}
      </dd>
    </div>
  )
}

export type StatusListener = (order: OrderOut) => void

interface TrackerProps {
  token: string
  initial: OrderOut
  onStatus?: StatusListener | undefined
}

export function OrderTracker({ token, initial, onStatus }: TrackerProps) {
  const { strings } = useLanguage()
  const { order: current, live } = useOrderEvents(token, initial)

  useEffect(() => {
    onStatus?.(current)
  }, [current, onStatus])
  const reached = new Map(current.status_history.map((event) => [event.status, event.at]))
  const steps: readonly OrderStatus[] =
    current.status === 'CANCELLED' ? [...ORDER_FLOW.filter((step) => reached.has(step)), 'CANCELLED'] : ORDER_FLOW

  const cancel = async () => {
    try {
      await api.cancelOrder(token, current.order_id)
    } catch {
      return
    }
  }

  return (
    <div className="space-y-4">
      <p role="status" aria-live="polite" className="sr-only">
        {`${strings.tracker}: ${statusLabel(current.status)}`}
      </p>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate text-base font-bold text-ink-strong">{current.restaurant_name}</p>
          <p className="text-xs text-muted tabular-nums">
            #{current.order_id.slice(0, 8)} · {rupees(current.total_amount)} · ETA {clock(current.estimated_delivery_at)}
          </p>
        </div>
        <span
          className={`shrink-0 rounded-full px-2.5 py-1 text-[11px] font-bold uppercase tracking-wide ${
            live ? 'bg-veg-soft text-veg-ink' : current.status === 'CANCELLED' ? 'bg-alert-soft text-alert' : 'bg-strip text-muted'
          }`}
        >
          <StageLabel text={live ? 'Live' : statusLabel(current.status)} />
        </span>
      </div>
      <RouteLine status={current.status} reached={[...reached.keys()]} />
      <DeliveryNote note={current.delivery_instructions} />
      <ol className="relative space-y-3 pl-1">
        {steps.map((step) => {
          const at = reached.get(step)
          const cancelled = step === 'CANCELLED'
          return (
            <li key={step} className={`flex items-center gap-3 text-sm ${at ? 'font-semibold text-ink' : 'text-faint'}`}>
              <span
                aria-hidden="true"
                className={`h-3 w-3 rounded-full border-2 ${
                  at ? (cancelled ? 'border-alert bg-alert' : 'border-veg bg-veg') : 'border-edge bg-canvas'
                }`}
              />
              <StageLabel className="flex-1" text={statusLabel(step)} stage={at ? 'reached' : 'waiting'} />
              <span className="text-[11px] tabular-nums">{at ? clock(at) : ''}</span>
            </li>
          )
        })}
      </ol>
      {current.can_cancel && (
        <Button variant="outline" className="w-full text-alert" onClick={() => void cancel()}>
          {strings.cancelOrder}
        </Button>
      )}
    </div>
  )
}

export function OrderCard({
  token,
  order,
  onStatus,
}: {
  token: string
  order: OrderOut | null
  onStatus?: StatusListener | undefined
}) {
  const { strings } = useLanguage()
  return (
    <section className="rounded-2xl border border-line bg-canvas p-5 shadow-[var(--shadow-card)]" aria-label={strings.tracker}>
      <SectionTitle title={strings.tracker} />
      <div className="mt-4">
        {order ? (
          <OrderTracker key={order.order_id} token={token} initial={order} onStatus={onStatus} />
        ) : (
          <p className="text-sm text-muted">{strings.trackerEmpty}</p>
        )}
      </div>
    </section>
  )
}

interface TracePaneProps {
  token: string
  trace: TraceEntry[]
  order: OrderOut | null
  usage: TokenUsage
  turnUsage: TokenUsage
  onStatus?: StatusListener | undefined
}

export function TracePane({ token, trace, order, usage, turnUsage, onStatus }: TracePaneProps) {
  const { strings } = useLanguage()
  return (
    <div className="space-y-6">
      <OrderCard token={token} order={order} onStatus={onStatus} />
      {order && <OrderBill order={order} token={token} />}
      <section className="rounded-2xl border border-line bg-canvas p-5 shadow-[var(--shadow-card)]" aria-label={strings.trace}>
        <SectionTitle title={strings.toolTrace} />
        <dl className="mt-3 space-y-1 rounded-xl bg-strip px-3 py-2 text-xs text-muted tabular-nums">
          <TokenCount label={strings.tokensTurn} usage={turnUsage} />
          <TokenCount label={strings.tokensSession} usage={usage} />
        </dl>
        <div className="mt-2 max-h-[420px] overflow-y-auto">
          {trace.length === 0 ? (
            <p className="py-2 text-sm text-muted">{strings.traceEmpty}</p>
          ) : (
            <ol className="divide-y divide-line">
              {[...trace].reverse().map((entry, index) => (
                <TraceRow key={`${entry.id}-${trace.length - index}`} entry={entry} />
              ))}
            </ol>
          )}
        </div>
      </section>
    </div>
  )
}
