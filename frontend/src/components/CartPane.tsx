import { Link } from 'react-router'
import { api } from '../api/endpoints'
import type { CartView, PreviewOrderResponse } from '../api/types'
import { rupees } from '../format'
import { useLanguage } from '../i18n/context'
import { ConfirmationCard } from './ConfirmationCard'
import { QuantityStepper } from './QuantityStepper'
import { ICONS } from './icons'
import { Button, DietMark, Icon } from './ui'

const MAX_QUANTITY = 20

interface CartPaneProps {
  token: string
  cart: CartView | null
  preview: PreviewOrderResponse | null
  busy: boolean
  onCart: (cart: CartView) => void
  onPreview: () => Promise<void>
  onDismissPreview: () => void
  onConfirm: (preview: PreviewOrderResponse, accepted: boolean, key: string) => Promise<void>
  onError: (error: unknown) => void
}

export function CartPane({
  token,
  cart,
  preview,
  busy,
  onCart,
  onPreview,
  onDismissPreview,
  onConfirm,
  onError,
}: CartPaneProps) {
  const { strings } = useLanguage()
  const items = cart?.items ?? []

  const mutate = async (action: () => Promise<CartView>) => {
    try {
      onDismissPreview()
      onCart(await action())
    } catch (error) {
      onError(error)
    }
  }

  return (
    <section className="rounded-2xl border border-line bg-canvas shadow-[var(--shadow-card)]" aria-label={strings.cart}>
      {items.length === 0 ? (
        <div className="flex flex-col items-center px-6 py-14 text-center">
          <span className="flex h-16 w-16 items-center justify-center rounded-full bg-strip text-faint">
            <Icon path={ICONS.cart} className="h-8 w-8" />
          </span>
          <p className="mt-5 text-lg font-bold text-ink-strong">{strings.emptyCart}</p>
          <Link
            to="/"
            className="mt-5 rounded-xl bg-brand px-5 py-2.5 text-sm font-bold uppercase tracking-wide text-white hover:bg-brand-deep"
          >
            {strings.continueBrowsing}
          </Link>
        </div>
      ) : (
        <>
          <header className="flex items-center gap-3 border-b border-line px-5 py-4">
            <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-lg bg-strip text-sm font-extrabold text-muted">
              {(cart?.restaurant_name ?? '').slice(0, 2).toUpperCase()}
            </span>
            <div className="min-w-0">
              {cart?.restaurant_id ? (
                <Link
                  to={`/restaurants/${encodeURIComponent(cart.restaurant_id)}`}
                  className="block truncate text-[17px] font-bold text-ink-strong hover:text-brand"
                >
                  {cart.restaurant_name}
                </Link>
              ) : (
                <p className="truncate text-[17px] font-bold text-ink-strong">{cart?.restaurant_name}</p>
              )}
              <span className="mt-1 block h-0.5 w-8 bg-ink-strong" />
            </div>
          </header>
          <ul className="px-5 py-2">
            {items.map((item) => (
              <li key={item.dish_id} className="flex items-center gap-3 py-3">
                <DietMark dietType={item.diet_type} />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-ink">{item.name}</p>
                  <p className="text-xs text-faint tabular-nums">
                    {rupees(item.unit_price)}
                    {item.is_jain ? ' · Jain' : ''}
                  </p>
                </div>
                <QuantityStepper
                  compact
                  name={item.name}
                  quantity={item.quantity}
                  max={MAX_QUANTITY}
                  disabled={busy}
                  onChange={(next) => void mutate(() => api.setQuantity(token, item.dish_id, next))}
                />
                <span className="w-16 text-right text-sm font-medium text-ink tabular-nums">
                  {rupees(item.line_total)}
                </span>
              </li>
            ))}
          </ul>
          <div className="border-t-[10px] border-strip px-5 py-4">
            <p className="text-sm font-bold text-ink-strong">{strings.billDetails}</p>
            <dl className="mt-3 space-y-2 text-sm">
              <div className="flex justify-between text-muted">
                <dt>{strings.subtotal}</dt>
                <dd className="tabular-nums">{rupees(cart?.subtotal ?? 0)}</dd>
              </div>
              <div className="flex justify-between border-t-2 border-ink-strong pt-3 text-base font-extrabold text-ink-strong">
                <dt>{strings.total}</dt>
                <dd className="tabular-nums">{rupees(cart?.total_amount ?? 0)}</dd>
              </div>
            </dl>
          </div>
          {!preview && (
            <div className="flex gap-2 border-t border-line p-4">
              <Button className="flex-1 py-3 uppercase tracking-wide" disabled={busy} onClick={() => void onPreview()}>
                {strings.review}
              </Button>
              <Button variant="ghost" disabled={busy} onClick={() => void mutate(() => api.clearCart(token))}>
                {strings.clear}
              </Button>
            </div>
          )}
        </>
      )}
      {preview && (
        <div className="border-t border-line p-4">
          <ConfirmationCard
            key={preview.confirmation_id}
            preview={preview}
            onDismiss={onDismissPreview}
            onConfirm={(accepted, key) => onConfirm(preview, accepted, key)}
          />
        </div>
      )}
    </section>
  )
}
