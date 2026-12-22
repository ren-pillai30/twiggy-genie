import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { ApiError } from '../api/client'
import { api } from '../api/endpoints'
import type { CartView, MenuDish, MenuResponse, UserOut } from '../api/types'
import { CategoryIndex, CategoryStrip } from '../components/CategoryNav'
import { Dialog } from '../components/Dialog'
import { DishRow } from '../components/DishRow'
import { LiveCart } from '../components/LiveCart'
import { MenuSection } from '../components/MenuSection'
import { MenuFilterChips, MenuSearch } from '../components/MenuToolbar'
import { QuantityStepper } from '../components/QuantityStepper'
import { RestaurantHeader } from '../components/RestaurantHeader'
import { SafetyCard } from '../components/SafetyCard'
import { Button, Notice } from '../components/ui'
import { closedLabel } from '../format'
import { useScrollSpy } from '../hooks/useScrollSpy'
import { useLanguage } from '../i18n/context'
import { groupByCategory } from '../menu/categories'
import { NO_FILTERS, selectDishes, topRatedIds, type MenuFilterKey, type MenuSort } from '../menu/filters'
import { allergenLabel } from '../profile'
import { displayVendorText } from '../vendorText'

const MAX_QUANTITY = 20
const CONFLICT = 'RESTAURANT_CONFLICT'

interface MenuPageProps {
  token: string
  user: UserOut | null
  cart: CartView | null
  genieBusy: boolean
  onCart: (cart: CartView) => void
  onReview: () => Promise<void>
  onAsk: (message: string) => void
}

interface LoadedMenu {
  key: string
  menu: MenuResponse | null
  error: string | null
}

function describeError(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.message : fallback
}

function MenuSkeleton() {
  return (
    <div aria-hidden="true" className="mx-auto flex max-w-[1360px] animate-pulse gap-6 px-4 pt-6 sm:px-6">
      <div className="hidden h-80 w-[220px] shrink-0 rounded-2xl bg-strip lg:block" />
      <div className="min-w-0 flex-1 space-y-4">
        <div className="h-40 rounded-2xl bg-strip" />
        <div className="h-11 rounded-xl bg-strip" />
        <div className="h-28 rounded-2xl bg-strip" />
        <div className="h-28 rounded-2xl bg-strip" />
        <div className="h-28 rounded-2xl bg-strip" />
      </div>
      <div className="hidden h-64 w-[320px] shrink-0 rounded-2xl bg-strip xl:block" />
    </div>
  )
}

export function MenuPage({ token, user, cart, genieBusy, onCart, onReview, onAsk }: MenuPageProps) {
  const { restaurantId = '' } = useParams()
  const navigate = useNavigate()
  const { strings } = useLanguage()
  const [loaded, setLoaded] = useState<LoadedMenu | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [search, setSearch] = useState('')
  const [filters, setFilters] = useState(NO_FILTERS)
  const [sort, setSort] = useState<MenuSort>('recommended')
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set())
  const [pending, setPending] = useState(false)
  const [conflictDish, setConflictDish] = useState<MenuDish | null>(null)
  const [attempt, setAttempt] = useState(0)

  const loadKey = `${restaurantId}#${user?.city ?? ''}#${attempt}`
  const current = loaded?.key === loadKey ? loaded : null
  const menu = current?.menu ?? null
  const loadError = current?.error ?? null

  useEffect(() => {
    const abort = new AbortController()
    api
      .menu(token, restaurantId, abort.signal)
      .then((response) => setLoaded({ key: loadKey, menu: response, error: null }))
      .catch((caught: unknown) => {
        if (!abort.signal.aborted) {
          setLoaded({ key: loadKey, menu: null, error: describeError(caught, strings.loadFailed) })
        }
      })
    return () => abort.abort()
  }, [token, restaurantId, loadKey, strings.loadFailed])

  const quantities = useMemo(
    () => new Map((cart?.items ?? []).map((line) => [line.dish_id, line.quantity])),
    [cart],
  )
  const topRated = useMemo(() => topRatedIds(menu?.dishes ?? []), [menu])
  const sections = useMemo(
    () => groupByCategory(selectDishes(menu?.dishes ?? [], search, filters, sort)),
    [menu, search, filters, sort],
  )
  const sectionIds = useMemo(() => sections.map((section) => section.id), [sections])
  const { active, jumpTo } = useScrollSpy(sectionIds)

  const mutate = async (action: () => Promise<CartView>, onConflict?: () => void) => {
    setPending(true)
    setActionError(null)
    try {
      onCart(await action())
      setConflictDish(null)
    } catch (caught) {
      if (onConflict && caught instanceof ApiError && caught.code === CONFLICT) {
        onConflict()
      } else {
        setConflictDish(null)
        setActionError(describeError(caught, strings.loadFailed))
      }
    } finally {
      setPending(false)
    }
  }

  const add = (dish: MenuDish) =>
    void mutate(
      () => api.addToCart(token, dish.id, false),
      () => setConflictDish(dish),
    )
  const replaceWith = (dish: MenuDish) => void mutate(() => api.addToCart(token, dish.id, true))
  const setQuantity = (dishId: string, next: number) => void mutate(() => api.setQuantity(token, dishId, next))

  const review = async () => {
    setPending(true)
    try {
      await onReview()
    } finally {
      setPending(false)
    }
  }

  const toggleFilter = (key: MenuFilterKey) => setFilters((previous) => ({ ...previous, [key]: !previous[key] }))
  const setOpen = (id: string, open: boolean) =>
    setCollapsed((previous) => {
      const next = new Set(previous)
      if (open) {
        next.delete(id)
      } else {
        next.add(id)
      }
      return next
    })
  const selectCategory = (id: string) => {
    setOpen(id, true)
    jumpTo(id)
  }
  const resetView = () => {
    setSearch('')
    setFilters(NO_FILTERS)
  }

  if (loadError) {
    return (
      <div className="mx-auto max-w-[800px] space-y-3 px-4 pt-10 sm:px-6">
        <Notice tone="error">{loadError}</Notice>
        <div className="flex gap-3">
          <Button variant="outline" onClick={() => setAttempt((count) => count + 1)}>
            {strings.retry}
          </Button>
          <Link to="/" className="inline-flex items-center px-3 text-sm font-bold text-brand-deep">
            {strings.continueBrowsing}
          </Link>
        </div>
      </div>
    )
  }

  if (!menu) {
    return <MenuSkeleton />
  }

  const { restaurant } = menu
  const closed = !restaurant.is_open_now
  const cartIsHere = cart?.restaurant_id === restaurant.id
  const cartLocked = cartIsHere && closed

  const renderDish = (dish: MenuDish) => {
    const quantity = quantities.get(dish.id) ?? 0
    const orderable = dish.is_available && dish.safe_for_user && !closed
    const blockedLabel = closed
      ? closedLabel(restaurant.opens_at, strings.opensAt, strings.closed)
      : !dish.is_available
        ? strings.unavailable
        : strings.notForYou
    return (
      <DishRow
        key={dish.id}
        name={dish.name}
        price={dish.price}
        dietType={dish.diet_type}
        isJain={dish.is_jain}
        description={displayVendorText(dish.untrusted_vendor_description)}
        flagged={dish.vendor_text_redacted ? strings.vendorTextHidden : null}
        rating={dish.rating}
        spiceLevel={dish.spice_level}
        topRated={topRated.has(dish.id)}
        meta={dish.prep_time_min !== null ? `${dish.prep_time_min} ${strings.minutes} ${strings.prep}` : null}
        tags={[
          ...dish.allergens.map((allergen) => `${strings.contains} ${allergenLabel(allergen)}`),
          ...dish.blocked_reasons,
        ]}
        muted={!orderable}
        action={
          quantity > 0 ? (
            <QuantityStepper
              name={dish.name}
              quantity={quantity}
              max={MAX_QUANTITY}
              disabled={pending || closed}
              onChange={(next) => setQuantity(dish.id, next)}
            />
          ) : (
            <>
              <Button
                variant="add"
                className="h-10 w-full"
                disabled={!orderable || pending}
                aria-label={`${strings.add} ${dish.name}`}
                onClick={() => add(dish)}
              >
                {strings.add}
              </Button>
              {!orderable && (
                <span className="mt-1.5 text-center text-[11px] font-semibold text-muted">{blockedLabel}</span>
              )}
            </>
          )
        }
      />
    )
  }

  return (
    <div className="mx-auto max-w-[1360px] pb-24 pt-4 sm:px-6 lg:pt-5 xl:pb-8">
      <div className="flex items-start gap-6">
        <aside className="sticky top-[calc(var(--header-h)+1.25rem)] hidden max-h-[calc(100dvh-var(--header-h)-2.5rem)] w-[220px] shrink-0 space-y-5 overflow-y-auto lg:block">
          <CategoryIndex sections={sections} active={active} onSelect={selectCategory} />
          {user && <SafetyCard user={user} hiddenCount={menu.hidden_unsafe_count} />}
        </aside>

        <div className="min-w-0 flex-1">
          <div className="px-4 sm:px-0">
            <nav aria-label="Breadcrumb" className="mb-3 flex items-center gap-1.5 text-xs font-medium text-muted">
              <Link to="/" className="hover:text-ink">
                {strings.home}
              </Link>
              <span aria-hidden="true">/</span>
              <span>{restaurant.city}</span>
              <span aria-hidden="true">/</span>
              <span className="truncate text-ink">{restaurant.name}</span>
            </nav>
            <RestaurantHeader
              restaurant={restaurant}
              onAskGenie={() =>
                void navigate('/genie', { state: { draft: `${strings.askMenuPrompt} ${restaurant.name}: ` } })
              }
            />
            {menu.hidden_unsafe_count > 0 && (
              <p className="mt-3 rounded-xl bg-brand-soft px-4 py-2.5 text-[13px] font-semibold text-brand-deep tabular-nums lg:hidden">
                {menu.hidden_unsafe_count} {strings.hiddenUnsafe}
              </p>
            )}
          </div>

          <div className="sticky top-[calc(var(--header-h)-1px)] z-20 mt-2 bg-canvas sm:-mx-6 lg:mx-0">
            <MenuSearch search={search} sort={sort} onSearch={setSearch} onSort={setSort} />
            <CategoryStrip sections={sections} active={active} onSelect={selectCategory} />
            <div className="hidden lg:block">
              <MenuFilterChips filters={filters} onToggle={toggleFilter} />
            </div>
          </div>
          <div className="sm:-mx-6 lg:hidden">
            <MenuFilterChips filters={filters} onToggle={toggleFilter} />
          </div>

          {actionError && (
            <div className="sticky top-[calc(var(--header-h)+var(--menu-bar-h)+3.5rem)] z-20 mx-4 my-2 sm:mx-0">
              <Notice tone="error">{actionError}</Notice>
            </div>
          )}

          {sections.length === 0 ? (
            <div className="mx-4 mt-4 flex flex-col items-center gap-4 rounded-2xl bg-strip px-6 py-10 text-center sm:mx-0">
              <p className="text-[15px] font-medium text-muted">{strings.noDishes}</p>
              <Button variant="outline" onClick={resetView}>
                {strings.clearFilters}
              </Button>
            </div>
          ) : (
            sections.map((section) => {
              const open = !collapsed.has(section.id)
              return (
                <MenuSection
                  key={section.id}
                  section={section}
                  open={open}
                  onToggle={() => setOpen(section.id, !open)}
                  renderDish={renderDish}
                />
              )
            })
          )}
        </div>

        <aside className="sticky top-[calc(var(--header-h)+1.25rem)] hidden w-[320px] shrink-0 xl:block">
          <LiveCart
            cart={cart}
            budget={user?.budget ?? null}
            etaMinutes={cartIsHere ? restaurant.eta_minutes : null}
            maxQuantity={MAX_QUANTITY}
            busy={pending || cartLocked}
            reviewDisabled={cartLocked || genieBusy}
            pickDisabled={closed || genieBusy}
            onQuantity={setQuantity}
            onReview={() => void review()}
            onPick={() => onAsk(`${strings.pickPrompt} ${restaurant.name}`)}
          />
        </aside>
      </div>

      {conflictDish && (
        <Dialog
          title={strings.replaceTitle}
          onClose={() => setConflictDish(null)}
          actions={
            <>
              <Button variant="outline" onClick={() => setConflictDish(null)}>
                {strings.replaceNo}
              </Button>
              <Button disabled={pending} onClick={() => replaceWith(conflictDish)}>
                {strings.replaceYes}
              </Button>
            </>
          }
        >
          {strings.replaceBody}
        </Dialog>
      )}
    </div>
  )
}
