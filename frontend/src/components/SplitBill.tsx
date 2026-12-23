import { useEffect, useState } from 'react'
import { api } from '../api/endpoints'
import type { GroupLine, OrderOut, OrderSplit } from '../api/types'
import { rupees } from '../format'
import { useLanguage } from '../i18n/context'
import { testPaymentPath } from '../payment'
import { sharesByPerson } from '../split'
import { PaymentQr } from './PaymentQr'

interface SplitBillProps {
  lines: GroupLine[]
  unassigned?: number
  orderId?: string | null
}

export function SplitBill({ lines, unassigned = 0, orderId = null }: SplitBillProps) {
  const { strings } = useLanguage()
  const people = sharesByPerson(lines)
  if (people.length === 0) {
    return null
  }
  return (
    <section aria-label={strings.splitBill}>
      <h3 className="text-base font-extrabold text-ink-strong">{strings.splitBill}</h3>
      <ul className={`mt-3 grid gap-3 ${orderId ? 'sm:grid-cols-2' : ''}`}>
        {people.map((person) => (
          <li key={person.name} className="min-w-0 rounded-xl border border-line p-3.5 text-sm">
            <p className="break-words font-bold text-ink-strong tabular-nums">
              {strings.owes.replace('{name}', () => person.name).replace('{amount}', () => rupees(person.amount))}
            </p>
            <p className="mt-1 break-words text-xs leading-relaxed text-muted tabular-nums">
              {person.items.map((item) => `${item.quantity} × ${item.dish_name}`).join(', ')}
            </p>
            {orderId && (
              <div className="mt-3">
                <PaymentQr path={testPaymentPath(orderId, person)} person={person.name} />
              </div>
            )}
          </li>
        ))}
      </ul>
      {unassigned > 0 && (
        <p className="mt-3 text-sm text-muted tabular-nums">
          {strings.splitUnassigned}: <span className="font-bold text-ink">{rupees(unassigned)}</span>
        </p>
      )}
      {!orderId && <p className="mt-3 text-xs text-muted">{strings.splitQrLater}</p>}
    </section>
  )
}

export function OrderSplitBill({ token, order }: { token: string; order: OrderOut }) {
  const [loaded, setLoaded] = useState<{ id: string; split: OrderSplit } | null>(null)
  const { order_id: orderId } = order

  useEffect(() => {
    const abort = new AbortController()
    api
      .orderSplit(token, orderId, abort.signal)
      .then((split) => setLoaded({ id: orderId, split }))
      .catch(() => undefined)
    return () => abort.abort()
  }, [token, orderId])

  if (order.status === 'CANCELLED' || loaded?.id !== orderId || loaded.split.lines.length === 0) {
    return null
  }
  return (
    <div className="mt-5 border-t border-line pt-4">
      <SplitBill lines={loaded.split.lines} unassigned={loaded.split.unassigned_total} orderId={orderId} />
    </div>
  )
}
