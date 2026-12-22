import { useCallback, useRef } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router'
import type { CartView, OrderOut, OrderStatus } from '../api/types'
import { useAuth } from '../auth/context'
import { AppHeader } from '../components/AppHeader'
import { CartBar } from '../components/CartBar'
import { CartPane } from '../components/CartPane'
import { GeniePane } from '../components/GeniePane'
import { GroupPanel } from '../components/GroupPanel'
import { Toast } from '../components/Toast'
import { OrderCard, TracePane } from '../components/TracePane'
import { useGenie } from '../hooks/useGenie'
import { useGroupOrder } from '../hooks/useGroupOrder'
import { statusLabel } from '../format'
import { useLanguage } from '../i18n/context'
import { DiscoverPage } from './DiscoverPage'
import { MenuPage } from './MenuPage'
import { ProfilePage } from './ProfilePage'

const BAR_HIDDEN_ON = new Set(['/cart', '/genie', '/profile'])
const STATUS_RANK: Record<OrderStatus, number> = {
  PLACED: 0,
  ACCEPTED: 1,
  PREPARING: 2,
  OUT_FOR_DELIVERY: 3,
  DELIVERED: 4,
  CANCELLED: 5,
}

export function Workspace({ token }: { token: string }) {
  const { user, logout } = useAuth()
  const genie = useGenie(token)
  const { state, setCart, dismissPreview, report, announce, setOrder } = genie
  const { strings } = useLanguage()
  const announced = useRef(new Map<string, OrderStatus>())
  const { pathname } = useLocation()

  const updateCart = useCallback(
    (cart: CartView) => {
      dismissPreview()
      setCart(cart)
    },
    [dismissPreview, setCart],
  )
  const groupOrder = useGroupOrder(token, updateCart, report)
  const onOrderStatus = useCallback(
    (order: OrderOut) => {
      const previous = announced.current.get(order.order_id)
      const advanced = STATUS_RANK[order.status] > STATUS_RANK[previous ?? 'PLACED']
      if (previous !== undefined && !advanced) {
        return
      }
      announced.current.set(order.order_id, order.status)
      if (advanced) {
        setOrder(order)
        announce(`#${order.order_id.slice(0, 8)} · ${order.restaurant_name} ${strings.orderStatus} ${statusLabel(order.status)}.`)
      }
    },
    [announce, setOrder, strings.orderStatus],
  )
  const cartCount = state.cart?.item_count ?? 0
  const lastEntry = state.entries.at(-1)
  const notice = lastEntry?.role === 'notice' && pathname !== '/genie' ? lastEntry : null

  return (
    <div className="min-h-full bg-canvas">
      <AppHeader user={user} cartCount={cartCount} onLogout={logout} />
      <main>
        <Routes>
          <Route index element={<DiscoverPage token={token} user={user} />} />
          <Route
            path="restaurants/:restaurantId"
            element={<MenuPage token={token} cart={state.cart} onCart={updateCart} />}
          />
          <Route
            path="genie"
            element={
              <div className="mx-auto grid max-w-[1360px] gap-6 px-4 py-4 sm:px-6 sm:py-5 lg:grid-cols-[1.6fr_1fr]">
                <GeniePane
                  entries={state.entries}
                  streaming={state.streaming}
                  onSend={(message) => void genie.send(message)}
                  onStop={genie.stop}
                />
                <TracePane
                  token={token}
                  trace={state.trace}
                  order={state.order}
                  usage={state.usage}
                  onStatus={onOrderStatus}
                />
              </div>
            }
          />
          <Route
            path="cart"
            element={
              <div className="mx-auto grid max-w-[1360px] items-start gap-6 px-4 py-4 sm:px-6 sm:py-5 lg:grid-cols-[1.4fr_1fr]">
                <CartPane
                  token={token}
                  cart={state.cart}
                  preview={state.preview}
                  busy={state.streaming}
                  onCart={setCart}
                  onPreview={genie.requestPreview}
                  onDismissPreview={dismissPreview}
                  onConfirm={genie.confirmOrder}
                  onError={report}
                />
                <OrderCard token={token} order={state.order} onStatus={onOrderStatus} />
              </div>
            }
          />
          <Route
            path="group"
            element={
              <div className="mx-auto max-w-[800px] px-4 py-4 sm:px-6 sm:py-5">
                <GroupPanel
                  controls={groupOrder}
                  restaurantId={state.cart?.restaurant_id ?? null}
                  restaurantName={state.cart?.restaurant_name ?? null}
                  onError={report}
                />
              </div>
            }
          />
          {user && <Route path="profile" element={<ProfilePage key={user.id} user={user} />} />}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
      <Toast notice={notice} />
      {state.cart && cartCount > 0 && !BAR_HIDDEN_ON.has(pathname) && <CartBar cart={state.cart} />}
    </div>
  )
}
