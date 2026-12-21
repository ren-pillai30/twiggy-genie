import { api } from '../api/endpoints'
import type { CartView, PreviewOrderResponse } from '../api/types'
import { rupees } from '../format'
import { useLanguage } from '../i18n/context'
import { ConfirmationCard } from './ConfirmationCard'
import { GroupPanel } from './GroupPanel'
import { Button, Eyebrow, PaneHeader } from './ui'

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
    <section className="flex min-h-0 flex-col border-line lg:border-r" aria-label={strings.cart}>
      <PaneHeader
        index="02"
        title={strings.cart}
        aside={cart?.restaurant_name ? <Eyebrow>{cart.restaurant_name}</Eyebrow> : undefined}
      />
      <div className="flex-1 overflow-y-auto">
        <div className="space-y-4 px-5 py-4">
          {items.length === 0 ? (
            <p className="font-serif text-lg italic text-dim">{strings.emptyCart}</p>
          ) : (
            <>
              <ul className="divide-y divide-line">
                {items.map((item) => (
                  <li key={item.dish_id} className="flex items-center gap-3 py-3">
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-[15px]">{item.name}</p>
                      <p className="font-mono text-xs text-faint">
                        {rupees(item.unit_price)} · {item.diet_type}
                        {item.is_jain ? ' · jain' : ''}
                      </p>
                    </div>
                    <div className="flex items-center border border-line">
                      <button
                        type="button"
                        aria-label={`Decrease ${item.name}`}
                        className="px-2 py-1 text-dim hover:text-paper"
                        disabled={busy}
                        onClick={() => void mutate(() => api.setQuantity(token, item.dish_id, item.quantity - 1))}
                      >
                        −
                      </button>
                      <span className="w-7 text-center font-mono text-sm">{item.quantity}</span>
                      <button
                        type="button"
                        aria-label={`Increase ${item.name}`}
                        className="px-2 py-1 text-dim hover:text-paper disabled:text-faint"
                        disabled={busy || item.quantity >= 20}
                        onClick={() => void mutate(() => api.setQuantity(token, item.dish_id, item.quantity + 1))}
                      >
                        +
                      </button>
                    </div>
                    <span className="w-20 text-right font-mono text-sm">{rupees(item.line_total)}</span>
                  </li>
                ))}
              </ul>
              <div className="flex items-baseline justify-between border-t border-paper pt-3">
                <span className="font-serif text-lg italic">{strings.subtotal}</span>
                <span className="font-mono text-lg">{rupees(cart?.subtotal ?? 0)}</span>
              </div>
              {!preview && (
                <div className="flex gap-2">
                  <Button className="flex-1" disabled={busy} onClick={() => void onPreview()}>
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
            <ConfirmationCard
              key={preview.confirmation_id}
              preview={preview}
              onDismiss={onDismissPreview}
              onConfirm={(accepted, key) => onConfirm(preview, accepted, key)}
            />
          )}
        </div>
        <GroupPanel token={token} restaurantId={cart?.restaurant_id ?? null} onCart={onCart} onError={onError} />
      </div>
    </section>
  )
}
