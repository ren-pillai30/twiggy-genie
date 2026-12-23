import { QRCodeSVG } from 'qrcode.react'
import type { OrderOut } from '../api/types'
import { dateTime, rupees } from '../format'
import { useLanguage } from '../i18n/context'
import { orderReference, testPaymentPath } from '../payment'
import { DeliveryNote } from './DeliveryNoteField'
import { SectionTitle } from './ui'

export function OrderBill({ order, wide = false }: { order: OrderOut; wide?: boolean }) {
  const { strings } = useLanguage()
  const reference = orderReference(order.order_id)
  const path = testPaymentPath(order.order_id)
  const cancelled = order.status === 'CANCELLED'

  return (
    <section className="rounded-2xl border border-line bg-canvas p-5 shadow-[var(--shadow-card)]" aria-label={strings.bill}>
      <SectionTitle
        title={strings.bill}
        aside={<span className="text-xs font-semibold text-muted tabular-nums">#{reference}</span>}
      />
      <div className={`mt-4 flex flex-col gap-5 sm:flex-row sm:items-start ${wide ? '' : 'lg:flex-col xl:flex-row'}`}>
        <div className="w-full min-w-0 flex-1 text-sm">
          <p className="break-words font-bold text-ink-strong">{order.restaurant_name}</p>
          <p className="text-xs text-muted tabular-nums">{dateTime(order.placed_at)}</p>
          <ul className="mt-3 divide-y divide-line border-y border-line">
            {order.items.map((item) => (
              <li key={item.dish_id} className="flex justify-between gap-3 py-2 text-ink">
                <span className="min-w-0 break-words">
                  {item.name}
                  <span className="block text-xs text-muted tabular-nums">
                    {item.quantity} × {rupees(item.unit_price)}
                  </span>
                </span>
                <span className="font-medium tabular-nums">{rupees(item.line_total)}</span>
              </li>
            ))}
          </ul>
          <dl className="mt-3 space-y-1.5">
            <div className="flex justify-between text-muted">
              <dt>{strings.subtotal}</dt>
              <dd className="tabular-nums">{rupees(order.subtotal)}</dd>
            </div>
            <div className="flex justify-between text-base font-extrabold text-ink-strong">
              <dt>{strings.total}</dt>
              <dd className="tabular-nums">{rupees(order.total_amount)}</dd>
            </div>
            {order.delivery_address && (
              <div className="flex justify-between gap-4 text-xs text-muted">
                <dt className="shrink-0">{strings.deliverTo}</dt>
                <dd className="min-w-0 break-words text-right">{order.delivery_address}</dd>
              </div>
            )}
          </dl>
          {order.delivery_instructions && (
            <div className="mt-3">
              <DeliveryNote note={order.delivery_instructions} />
            </div>
          )}
        </div>
        {cancelled ? (
          <p className="rounded-xl bg-alert-soft px-3.5 py-2.5 text-sm font-medium text-alert">{strings.billCancelled}</p>
        ) : (
          <div className="mx-auto w-40 shrink-0 text-center">
            <a
              href={path}
              target="_blank"
              rel="noopener noreferrer"
              aria-label={strings.openTestPayment}
              className="block rounded-xl border border-line bg-white p-2"
            >
              <QRCodeSVG
                value={`${window.location.origin}${path}`}
                title={strings.scanToPay}
                marginSize={4}
                className="h-auto w-full"
              />
            </a>
            <p className="mt-2 text-sm font-bold text-ink-strong">{strings.scanToPay}</p>
            <p className="text-xs text-muted">{strings.testPaymentNote}</p>
          </div>
        )}
      </div>
    </section>
  )
}
