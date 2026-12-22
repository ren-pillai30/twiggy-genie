import { Link } from 'react-router'
import type { CartView } from '../api/types'
import { rupees } from '../format'
import { useLanguage } from '../i18n/context'
import { HIGH_VALUE_LIMIT, spendLevel, type SpendLevel } from '../menu/budget'
import { BouncingDotsLoader } from './BouncingDotsLoader'
import { QuantityStepper } from './QuantityStepper'
import { ICONS } from './icons'
import { Button, DietMark, Icon } from './ui'

const BAR_TONE: Record<SpendLevel, string> = { ok: 'bg-veg', near: 'bg-brand', over: 'bg-alert' }

function BudgetMeter({ total, budget }: { total: number; budget: number | null }) {
  const { strings } = useLanguage()
  if (budget === null || budget <= 0) {
    return (
      <Link to="/profile" className="text-[13px] font-bold text-brand-deep hover:underline">
        {strings.setBudget}
      </Link>
    )
  }
  const level = spendLevel(total, budget)
  return (
    <div>
      <div className="flex justify-between gap-2 text-[13px] text-muted tabular-nums">
        <span>
          {strings.budget} {rupees(budget)}
        </span>
        <span className={level === 'over' ? 'font-bold text-alert' : ''}>
          {level === 'over'
            ? `${rupees(total - budget)} ${strings.overBudget}`
            : `${rupees(budget - total)} ${strings.budgetLeft}`}
        </span>
      </div>
      <div
        role="progressbar"
        aria-label={strings.budget}
        aria-valuemin={0}
        aria-valuemax={budget}
        aria-valuenow={Math.min(total, budget)}
        aria-valuetext={`${rupees(total)} / ${rupees(budget)}`}
        className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-strip"
      >
        <div
          className={`h-full w-full origin-left rounded-full transition-transform duration-300 ease-[var(--ease-snap)] ${BAR_TONE[level]}`}
          style={{ transform: `scaleX(${Math.min(total / budget, 1)})` }}
        />
      </div>
    </div>
  )
}

function HighValueBadge({ cart }: { cart: CartView }) {
  const { strings } = useLanguage()
  const over = cart.requires_high_value_ack
  if (!over && spendLevel(cart.total_amount, HIGH_VALUE_LIMIT) === 'ok') {
    return null
  }
  return (
    <p
      role="status"
      className={`rounded-lg px-3 py-2 text-[13px] font-semibold leading-snug ${
        over ? 'bg-alert-soft text-alert' : 'bg-brand-soft text-brand-deep'
      }`}
    >
      {over ? strings.aboveHighValue : strings.nearHighValue}
    </p>
  )
}

interface LiveCartProps {
  cart: CartView | null
  loading: boolean
  reviewing: boolean
  budget: number | null
  etaMinutes: number | null
  maxQuantity: number
  busy: boolean
  reviewDisabled: boolean
  pickDisabled: boolean
  onQuantity: (dishId: string, next: number) => void
  onReview: () => void
  onPick: () => void
}

export function LiveCart({
  cart,
  loading,
  reviewing,
  budget,
  etaMinutes,
  maxQuantity,
  busy,
  reviewDisabled,
  pickDisabled,
  onQuantity,
  onReview,
  onPick,
}: LiveCartProps) {
  const { strings } = useLanguage()

  if (loading) {
    return (
      <section aria-label={strings.cart} className="rounded-2xl border border-line p-8">
        <BouncingDotsLoader compact />
      </section>
    )
  }

  if (!cart || cart.items.length === 0) {
    return (
      <section aria-label={strings.cart} className="rounded-2xl border border-line p-5 text-center">
        <Icon path={ICONS.cart} className="mx-auto h-9 w-9 text-faint" />
        <h2 className="mt-3 text-base font-extrabold text-ink-strong">{strings.emptyCart}</h2>
        <p className="mt-1 text-sm text-muted">{strings.emptyCartHint}</p>
        <Button className="mt-4 w-full" disabled={pickDisabled} onClick={onPick}>
          <Icon path={ICONS.genie} className="h-4 w-4" />
          {strings.pickForMe}
        </Button>
      </section>
    )
  }

  return (
    <section
      aria-label={strings.cart}
      className="flex max-h-[calc(100dvh-var(--header-h)-2.5rem)] flex-col rounded-2xl border border-line"
    >
      <header className="shrink-0 border-b border-line px-4 py-3">
        <h2 className="flex items-baseline justify-between gap-2 text-base font-extrabold text-ink-strong">
          {strings.cart}
          <span className="text-[13px] font-semibold text-muted tabular-nums">
            {cart.item_count} {cart.item_count === 1 ? strings.item : strings.items}
          </span>
        </h2>
        <p className="truncate text-[13px] text-muted">{cart.restaurant_name}</p>
      </header>
      <ul className="min-h-[72px] divide-y divide-line overflow-y-auto overscroll-contain px-4">
        {cart.items.map((item) => (
          <li key={item.dish_id} className="py-3">
            <div className="flex items-start gap-2">
              <span className="flex pt-0.5">
                <DietMark dietType={item.diet_type} />
              </span>
              <p className="min-w-0 break-words text-sm font-medium leading-snug text-ink">{item.name}</p>
            </div>
            <div className="mt-2 flex items-center justify-between gap-2 pl-6">
              <QuantityStepper
                compact
                name={item.name}
                quantity={item.quantity}
                max={maxQuantity}
                disabled={busy}
                onChange={(next) => onQuantity(item.dish_id, next)}
              />
              <span className="text-sm font-semibold text-ink tabular-nums">{rupees(item.line_total)}</span>
            </div>
          </li>
        ))}
      </ul>
      <div className="shrink-0 space-y-3 border-t border-line p-4">
        <dl className="space-y-1 text-sm">
          <div className="flex justify-between font-extrabold text-ink-strong">
            <dt>{strings.subtotal}</dt>
            <dd className="tabular-nums">{rupees(cart.subtotal)}</dd>
          </div>
          <div className="flex justify-between text-muted">
            <dt>{strings.eta}</dt>
            <dd className="tabular-nums">
              {etaMinutes === null ? strings.etaAtReview : `${strings.upTo} ${etaMinutes} ${strings.minutes}`}
            </dd>
          </div>
        </dl>
        <BudgetMeter total={cart.total_amount} budget={budget} />
        <HighValueBadge cart={cart} />
        {reviewing && <BouncingDotsLoader compact />}
        <Button className="w-full py-3" disabled={busy || reviewDisabled} onClick={onReview}>
          {strings.reviewAndPlace}
        </Button>
      </div>
    </section>
  )
}
