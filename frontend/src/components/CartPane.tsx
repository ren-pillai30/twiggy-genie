import { useState } from 'react'
import { Link } from 'react-router'
import { api } from '../api/endpoints'
import type { CartView } from '../api/types'
import { rupees } from '../format'
import { useSwaps } from '../hooks/useSwaps'
import { useLanguage } from '../i18n/context'
import { BouncingDotsLoader } from './BouncingDotsLoader'
import { QuantityStepper } from './QuantityStepper'
import { ICONS } from './icons'
import { Button, Chip, DietMark, Icon } from './ui'

const MAX_QUANTITY = 20

interface CartPaneProps {
  token: string
  cart: CartView | null
  loading: boolean
  busy: boolean
  onCart: (cart: CartView) => void
  onPreview: () => Promise<void>
  onError: (error: unknown) => void
}

export function CartPane({
  token,
  cart,
  loading,
  busy,
  onCart,
  onPreview,
  onError,
}: CartPaneProps) {
  const { strings } = useLanguage()
  const [reviewing, setReviewing] = useState(false)
  const items = cart?.items ?? []
  const swaps = useSwaps(token, cart, onCart)
  const locked = busy || reviewing || swaps.pending

  const mutate = async (action: () => Promise<CartView>) => {
    try {
      onCart(await action())
    } catch (error) {
      onError(error)
    }
  }

  const review = async () => {
    setReviewing(true)
    try {
      await onPreview()
    } finally {
      setReviewing(false)
    }
  }

  return (
    <section className="rounded-2xl border border-line bg-canvas shadow-[var(--shadow-card)]" aria-label={strings.cart}>
      {loading ? (
        <BouncingDotsLoader className="px-6 py-16" />
      ) : items.length === 0 ? (
        <div className="flex flex-col items-center px-6 py-14 text-center">
          <span className="flex h-16 w-16 items-center justify-center rounded-full bg-strip text-faint">
            <Icon path={ICONS.cart} className="h-8 w-8" />
          </span>
          <p className="mt-5 text-lg font-bold text-ink-strong">{strings.emptyCart}</p>
          <Link
            to="/"
            className="mt-5 rounded-xl bg-brand px-5 py-2.5 text-sm font-bold uppercase tracking-wide text-on-brand hover:bg-brand-deep"
          >
            {strings.continueBrowsing}
          </Link>
        </div>
      ) : (
        <>
          <header className="flex items-center gap-3 border-b border-line px-4 py-4 sm:px-5">
            <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-lg bg-strip text-sm font-extrabold text-muted">
              {(cart?.restaurant_name ?? '').slice(0, 2).toUpperCase()}
            </span>
            <div className="min-w-0">
              {cart?.restaurant_id ? (
                <Link
                  to={`/restaurants/${encodeURIComponent(cart.restaurant_id)}`}
                  className="block truncate text-[17px] font-bold text-ink-strong hover:text-badge"
                >
                  {cart.restaurant_name}
                </Link>
              ) : (
                <p className="truncate text-[17px] font-bold text-ink-strong">{cart?.restaurant_name}</p>
              )}
              <span className="mt-1 block h-0.5 w-8 bg-ink-strong" />
            </div>
          </header>
          <ul className="px-4 py-2 sm:px-5">
            {items.map((item) => (
              <li key={item.dish_id} className="flex flex-wrap items-center gap-x-3 gap-y-2 py-3">
                <DietMark dietType={item.diet_type} />
                <div className="min-w-[calc(100%-2rem)] flex-1 sm:min-w-40">
                  <p className="break-words text-sm font-medium text-ink">{item.name}</p>
                  <p className="text-xs text-muted tabular-nums">
                    {rupees(item.unit_price)}
                    {item.is_jain ? ' · Jain' : ''}
                  </p>
                </div>
                <span className="w-4 sm:hidden" aria-hidden="true" />
                <QuantityStepper
                  compact
                  name={item.name}
                  quantity={item.quantity}
                  max={MAX_QUANTITY}
                  disabled={locked}
                  onChange={(next) => void mutate(() => api.setQuantity(token, item.dish_id, next))}
                />
                <span className="ml-auto w-20 text-right text-sm font-medium text-ink tabular-nums">
                  {rupees(item.line_total)}
                </span>
                <div className="flex w-full flex-wrap gap-1.5 pl-7">
                  {swaps.kindsFor(item.dish_id).map((kind) => (
                    <Chip
                      key={kind}
                      active={false}
                      disabled={locked}
                      aria-pressed={undefined}
                      aria-label={`${strings.swapLabels[kind]}: ${item.name}`}
                      className="px-3 py-1.5 text-xs disabled:opacity-50"
                      onClick={() => void swaps.swap(item, kind)}
                    >
                      {strings.swapLabels[kind]}
                    </Chip>
                  ))}
                </div>
                {swaps.note?.dishId === item.dish_id && (
                  <p role="status" className={`w-full pl-7 text-xs font-semibold ${swaps.note.failed ? 'text-muted' : 'text-veg-ink'}`}>
                    {swaps.note.text}
                  </p>
                )}
              </li>
            ))}
          </ul>
          <div className="border-t-[10px] border-strip px-4 py-4 sm:px-5">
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
          {reviewing && <BouncingDotsLoader compact className="pb-4" />}
          <div className="flex flex-wrap justify-center gap-2 border-t border-line p-4">
            <Button className="flex-1 py-3" disabled={locked} onClick={() => void review()}>
              {strings.reviewAndPlace}
            </Button>
            <Button variant="ghost" disabled={locked} onClick={() => void mutate(() => api.clearCart(token))}>
              {strings.clear}
            </Button>
          </div>
        </>
      )}
    </section>
  )
}
