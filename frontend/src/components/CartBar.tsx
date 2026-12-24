import { Link } from 'react-router'
import type { CartView } from '../api/types'
import { rupees } from '../format'
import { useLanguage } from '../i18n/context'

export function CartBar({ cart }: { cart: CartView }) {
  const { strings } = useLanguage()
  return (
    <div className="animate-sheet fixed inset-x-0 bottom-0 z-40 border-t border-line bg-canvas pb-[env(safe-area-inset-bottom)] xl:hidden">
      <div className="px-3 py-2.5 sm:px-6">
        <Link
          to="/cart"
          className="mx-auto flex h-12 max-w-[800px] items-center justify-between gap-3 rounded-xl bg-veg-fill px-4 text-white transition-transform active:scale-[0.98]"
        >
          <span className="truncate text-sm font-bold tabular-nums">
            {cart.item_count} {cart.item_count === 1 ? strings.item : strings.items}{' '}
            <span aria-hidden="true" className="px-1 opacity-70">
              |
            </span>{' '}
            {rupees(cart.subtotal)}
          </span>
          <span className="shrink-0 text-sm font-extrabold">
            {strings.viewCart} <span aria-hidden="true">→</span>
          </span>
        </Link>
      </div>
    </div>
  )
}
