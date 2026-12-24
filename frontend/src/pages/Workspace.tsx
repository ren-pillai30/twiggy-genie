import { useCallback, useEffect, useRef, useState } from 'react'
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router'
import type { CartView, OrderOut, OrderStatus, PreviewOrderResponse, ToolResultPayload } from '../api/types'
import { applyToolResult } from '../appActions'
import { useAuth } from '../auth/context'
import { AppHeader } from '../components/AppHeader'
import { CartBar } from '../components/CartBar'
import { CartPane } from '../components/CartPane'
import { ConfirmationCard } from '../components/ConfirmationCard'
import { Dialog } from '../components/Dialog'
import { FavoritesProvider } from '../components/FavoritesProvider'
import { GeniePane } from '../components/GeniePane'
import { GroupPanel } from '../components/GroupPanel'
import { OrderBill } from '../components/OrderBill'
import { Toast } from '../components/Toast'
import { OrderCard, TracePane } from '../components/TracePane'
import { useGenie } from '../hooks/useGenie'
import { useGroupOrder } from '../hooks/useGroupOrder'
import { statusLabel } from '../format'
import { useLanguage } from '../i18n/context'
import { useTheme } from '../theme/context'
import { DiscoverPage } from './DiscoverPage'
import { MenuPage } from './MenuPage'
import { OrdersPage } from './OrdersPage'
import { ProfilePage } from './ProfilePage'

const BAR_HIDDEN_ON = new Set(['/cart', '/genie', '/orders', '/profile'])
const STATUS_RANK: Record<OrderStatus, number> = {
  PLACED: 0,
  ACCEPTED: 1,
  PREPARING: 2,
  OUT_FOR_DELIVERY: 3,
  DELIVERED: 4,
  CANCELLED: 5,
}

function draftFrom(state: unknown): string {
  return typeof state === 'object' && state !== null && 'draft' in state && typeof state.draft === 'string'
    ? state.draft
    : ''
}

export function Workspace({ token }: { token: string }) {
  const { user, logout, refreshProfile } = useAuth()
  const applyResult = useRef<(result: ToolResultPayload) => void>(() => undefined)
  const genie = useGenie(token, (result) => applyResult.current(result))
  const { state, setCart, dismissPreview, report, announce, setOrder } = genie
  const { strings, setLanguage } = useLanguage()
  const { setTheme } = useTheme()
  const announced = useRef(new Map<string, OrderStatus>())
  const { pathname, state: routeState } = useLocation()
  const navigate = useNavigate()
  const [review, setReview] = useState<{ id: string; pathname: string } | null>(null)

  if (review && review.pathname !== pathname) {
    setReview(null)
  }

  const updateCart = useCallback(
    (cart: CartView) => {
      dismissPreview()
      setCart(cart)
    },
    [dismissPreview, setCart],
  )
  const groupOrder = useGroupOrder(token, state.order, updateCart, report)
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

  useEffect(() => {
    applyResult.current = (result) =>
      applyToolResult(result, {
        refreshProfile: () => void refreshProfile().catch(report),
        showOrder: (order) => {
          announced.current.set(order.order_id, order.status)
          setOrder(order)
        },
        showGroup: groupOrder.show,
        setLanguage,
        setTheme,
      })
  })

  const requestReview = async () => {
    const preview = await genie.requestPreview()
    setReview(preview && { id: preview.confirmation_id, pathname })
  }
  const confirm = async (preview: PreviewOrderResponse, accepted: boolean, key: string, note = '') => {
    if (await genie.confirmOrder(preview, accepted, key, note)) {
      void navigate('/cart')
    }
  }
  const askGenie = (message: string) => {
    void genie.send(message)
    void navigate('/genie')
  }
  const reviewedHere = review?.id === state.preview?.confirmation_id && review?.pathname === pathname
  const reviewing = state.preview && (pathname === '/cart' || reviewedHere) ? state.preview : null
  const cartCount = state.cart?.item_count ?? 0
  const lastEntry = state.entries.at(-1)
  const notice = lastEntry?.role === 'notice' && pathname !== '/genie' ? lastEntry : null

  const groupPanel = (
    <GroupPanel
      token={token}
      controls={groupOrder}
      restaurantId={state.cart?.restaurant_id ?? null}
      restaurantName={state.cart?.restaurant_name ?? null}
      onError={report}
    />
  )

  return (
    <div className="min-h-full bg-canvas">
      <AppHeader user={user} cartCount={cartCount} onLogout={logout} />
      <main>
        <FavoritesProvider token={token} revision={state.favoriteEdits} onError={report}>
          <Routes>
            <Route index element={<DiscoverPage token={token} user={user} onCart={updateCart} />} />
            <Route
              path="restaurants/:restaurantId"
              element={
                <MenuPage
                  token={token}
                  user={user}
                  cart={state.cart}
                  cartLoading={state.cartLoading}
                  genieBusy={state.streaming}
                  onCart={updateCart}
                  onReview={requestReview}
                  onAsk={askGenie}
                />
              }
            />
            <Route
              path="genie"
              element={
                <div className="mx-auto grid max-w-[1360px] grid-cols-1 gap-6 px-4 py-4 sm:px-6 sm:py-5 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
                  <GeniePane
                    entries={state.entries}
                    streaming={state.streaming}
                    activity={state.activity}
                    initialDraft={draftFrom(routeState)}
                    onSend={(message) => void genie.send(message)}
                    onRetry={genie.retry}
                    onStop={genie.stop}
                  />
                  <div className="space-y-6">
                    {groupOrder.group && groupPanel}
                    <TracePane
                      token={token}
                      trace={state.trace}
                      order={state.order}
                      usage={state.usage}
                      turnUsage={state.turnUsage}
                      onStatus={onOrderStatus}
                    />
                  </div>
                </div>
              }
            />
            <Route
              path="cart"
              element={
                <div className="mx-auto grid max-w-[1360px] items-start grid-cols-1 gap-6 px-4 py-4 sm:px-6 sm:py-5 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
                  <CartPane
                    token={token}
                    cart={state.cart}
                    loading={state.cartLoading}
                    busy={state.streaming}
                    onCart={updateCart}
                    onPreview={requestReview}
                    onError={report}
                  />
                  <div className="space-y-6">
                    <OrderCard token={token} order={state.order} onStatus={onOrderStatus} />
                    {state.order && <OrderBill order={state.order} token={token} />}
                  </div>
                </div>
              }
            />
            <Route
              path="group"
              element={
                <div className="mx-auto max-w-[800px] px-4 py-4 sm:px-6 sm:py-5">
                  {groupPanel}
                </div>
              }
            />
            <Route path="orders" element={<OrdersPage token={token} onCart={updateCart} />} />
            {user && <Route path="profile" element={<ProfilePage key={user.id} token={token} user={user} />} />}
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </FavoritesProvider>
      </main>
      {reviewing && (
        <Dialog title={strings.reviewTitle} onClose={dismissPreview}>
          <ConfirmationCard
            key={reviewing.confirmation_id}
            preview={reviewing}
            initialNote={state.deliveryNote}
            onDismiss={dismissPreview}
            onConfirm={(accepted, key, note) => confirm(reviewing, accepted, key, note)}
          />
        </Dialog>
      )}
      <Toast notice={notice} />
      {state.cart && cartCount > 0 && !BAR_HIDDEN_ON.has(pathname) && <CartBar cart={state.cart} />}
    </div>
  )
}
