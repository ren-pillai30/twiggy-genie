import { Link } from 'react-router'
import type { CartView } from '../api/types'
import { rupees } from '../format'
import { useLanguage } from '../i18n/context'
import { ICONS } from './icons'
import { Icon } from './ui'

export function CartBar({ cart }: { cart: CartView }) {
  const { strings } = useLanguage()
  return (
    <div className="fixed inset-x-0 bottom-0 z-30 px-4 pb-4 sm:pb-6">
      <Link
        to="/cart"
        className="mx-auto flex h-12 max-w-[800px] items-center justify-between rounded-xl bg-veg px-5 text-white shadow-[var(--shadow-card)] hover:brightness-95"
      >
        <span className="text-sm font-bold tabular-nums">
          {cart.item_count} {strings.itemsAdded} <span className="px-1 opacity-70">|</span> {rupees(cart.subtotal)}
        </span>
        <span className="flex items-center gap-1.5 text-sm font-extrabold uppercase tracking-wide">
          {strings.viewCart}
          <Icon path={ICONS.cart} className="h-4 w-4" />
        </span>
      </Link>
    </div>
  )
}
