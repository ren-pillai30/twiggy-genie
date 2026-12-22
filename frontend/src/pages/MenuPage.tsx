import { useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router'
import { ApiError } from '../api/client'
import { api } from '../api/endpoints'
import type { CartView, MenuDish, MenuResponse } from '../api/types'
import { Dialog } from '../components/Dialog'
import { DishRow } from '../components/DishRow'
import { QuantityStepper } from '../components/QuantityStepper'
import { ICONS } from '../components/icons'
import { Button, DietMark, Icon, Notice, StarIcon } from '../components/ui'
import { closedLabel, twelveHour } from '../format'
import { useLanguage } from '../i18n/context'
import { displayVendorText } from '../vendorText'

const MAX_QUANTITY = 20
const CONFLICT = 'RESTAURANT_CONFLICT'

interface MenuPageProps {
  token: string
  cart: CartView | null
  onCart: (cart: CartView) => void
}

interface LoadedMenu {
  key: string
  menu: MenuResponse | null
  error: string | null
}

interface Section {
  name: string
  dishes: MenuDish[]
}

function groupByCategory(dishes: MenuDish[], fallback: string): Section[] {
  const sections = new Map<string, MenuDish[]>()
  for (const dish of dishes) {
    const key = dish.category?.trim() || fallback
    sections.set(key, [...(sections.get(key) ?? []), dish])
  }
  return [...sections].map(([name, items]) => ({ name, dishes: items }))
}

function matches(dish: MenuDish, term: string): boolean {
  return (
    dish.name.toLowerCase().includes(term) ||
    (dish.category ?? '').toLowerCase().includes(term) ||
    (dish.untrusted_vendor_description ?? '').toLowerCase().includes(term)
  )
}

function describeError(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.message : fallback
}

export function MenuPage({ token, cart, onCart }: MenuPageProps) {
  const { restaurantId = '' } = useParams()
  const { strings } = useLanguage()
  const [loaded, setLoaded] = useState<LoadedMenu | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [search, setSearch] = useState('')
  const [vegOnly, setVegOnly] = useState(false)
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set())
  const [pending, setPending] = useState<string | null>(null)
  const [conflictDish, setConflictDish] = useState<MenuDish | null>(null)
  const [attempt, setAttempt] = useState(0)

  const loadKey = `${restaurantId}#${attempt}`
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

  const sections = useMemo(() => {
    if (!menu) {
      return []
    }
    const term = search.trim().toLowerCase()
    const visible = menu.dishes.filter(
      (dish) => (!vegOnly || dish.diet_type === 'veg') && (!term || matches(dish, term)),
    )
    return groupByCategory(visible, strings.menuHeading)
  }, [menu, search, vegOnly, strings.menuHeading])

  const run = async (dishId: string, action: () => Promise<CartView>) => {
    setPending(dishId)
    setActionError(null)
    try {
      onCart(await action())
    } catch (caught) {
      setActionError(describeError(caught, strings.loadFailed))
    } finally {
      setPending(null)
    }
  }

  const add = async (dish: MenuDish, replaceCart: boolean) => {
    setPending(dish.id)
    setActionError(null)
    try {
      onCart(await api.addToCart(token, dish.id, replaceCart))
      setConflictDish(null)
    } catch (caught) {
      if (caught instanceof ApiError && caught.code === CONFLICT && !replaceCart) {
        setConflictDish(dish)
      } else {
        setConflictDish(null)
        setActionError(describeError(caught, strings.loadFailed))
      }
    } finally {
      setPending(null)
    }
  }

  const toggleSection = (name: string) =>
    setCollapsed((current) => {
      const next = new Set(current)
      if (next.has(name)) {
        next.delete(name)
      } else {
        next.add(name)
      }
      return next
    })

  if (loadError) {
    return (
      <div className="mx-auto max-w-[800px] space-y-3 px-4 pt-10 sm:px-6">
        <Notice tone="error">{loadError}</Notice>
        <div className="flex gap-3">
          <Button variant="outline" onClick={() => setAttempt((count) => count + 1)}>
            {strings.retry}
          </Button>
          <Link to="/" className="inline-flex items-center px-3 text-sm font-bold text-brand">
            {strings.continueBrowsing}
          </Link>
        </div>
      </div>
    )
  }

  if (!menu) {
    return (
      <div aria-hidden="true" className="mx-auto max-w-[800px] animate-pulse space-y-4 px-4 pt-10 sm:px-6">
        <div className="h-4 w-40 rounded bg-strip" />
        <div className="h-8 w-64 rounded bg-strip" />
        <div className="h-36 rounded-2xl bg-strip" />
        <div className="h-24 rounded-2xl bg-strip" />
        <div className="h-24 rounded-2xl bg-strip" />
      </div>
    )
  }

  const { restaurant } = menu
  const closed = !restaurant.is_open_now

  return (
    <div className="mx-auto max-w-[800px] px-4 pb-28 pt-4 sm:px-6">
      <nav aria-label="Breadcrumb" className="flex items-center gap-1.5 text-[11px] font-medium text-faint">
        <Link to="/" className="hover:text-ink">
          {strings.home}
        </Link>
        <span aria-hidden="true">/</span>
        <span>{restaurant.city}</span>
        <span aria-hidden="true">/</span>
        <span className="truncate text-muted">{restaurant.name}</span>
      </nav>

      <h1 className="mt-4 text-2xl font-extrabold tracking-tight text-ink-strong">{restaurant.name}</h1>

      <section className="mt-4 rounded-2xl bg-gradient-to-b from-canvas to-strip p-3 pt-0">
        <div className="flex items-start justify-between gap-4 rounded-2xl border border-line bg-canvas p-4 shadow-[var(--shadow-card)]">
          <div className="min-w-0 space-y-2">
            <p className="text-sm font-bold text-brand underline underline-offset-2">
              {restaurant.cuisines.join(', ')}
            </p>
            <p className="text-sm text-muted">{restaurant.area ?? restaurant.city}</p>
            <p className="flex items-center gap-1.5 text-sm font-bold text-ink-strong tabular-nums">
              <Icon path={ICONS.clock} className="h-4 w-4" />
              {restaurant.eta_minutes} {strings.minutes}
              {restaurant.distance_km !== null && (
                <span className="font-medium text-muted"> · {restaurant.distance_km.toFixed(1)} km</span>
              )}
            </p>
            <p className={`text-sm font-bold ${closed ? 'text-alert' : 'text-veg'}`}>
              {closed
                ? closedLabel(restaurant.opens_at, strings.opensAt, strings.closed)
                : `${strings.openNow}${restaurant.close_time ? ` · ${strings.openUntil} ${twelveHour(restaurant.close_time)}` : ''}`}
            </p>
          </div>
          <div className="shrink-0 rounded-xl border border-line px-3 py-2 text-center tabular-nums">
            <p className="flex items-center justify-center gap-1 border-b border-line pb-2 text-base font-extrabold text-veg">
              <StarIcon className="h-4 w-4" />
              {restaurant.rating.toFixed(1)}
            </p>
            <p className="pt-2 text-[11px] font-bold text-faint">
              {restaurant.safe_dish_count} {strings.dishesForYou}
            </p>
          </div>
        </div>
        {displayVendorText(restaurant.untrusted_vendor_description) && (
          <p className="break-words px-2 pt-3 text-sm leading-relaxed text-muted">
            {displayVendorText(restaurant.untrusted_vendor_description)}
          </p>
        )}
        {restaurant.vendor_text_redacted && (
          <p className="px-2 pt-1 text-xs font-semibold text-faint">{strings.vendorTextHidden}</p>
        )}
      </section>

      <p className="mt-6 text-center text-xs font-bold uppercase tracking-[0.25em] text-muted">
        {strings.menuHeading}
      </p>

      <div className="sticky top-16 z-20 -mx-4 mt-3 flex items-center gap-3 bg-canvas px-4 py-3 sm:top-[72px] sm:-mx-6 sm:px-6">
        <label className="relative flex-1">
          <span className="sr-only">{strings.menuSearch}</span>
          <input
            type="search"
            value={search}
            maxLength={100}
            onChange={(event) => setSearch(event.target.value)}
            placeholder={strings.menuSearch}
            className="h-11 w-full rounded-xl bg-strip pl-4 pr-10 text-[15px] font-medium text-ink placeholder:text-muted focus:outline-none focus:ring-2 focus:ring-brand"
          />
          <span className="pointer-events-none absolute right-3.5 top-1/2 -translate-y-1/2 text-muted">
            <Icon path={ICONS.search} className="h-4 w-4" />
          </span>
        </label>
        <button
          type="button"
          role="switch"
          aria-checked={vegOnly}
          onClick={() => setVegOnly((current) => !current)}
          className="flex shrink-0 items-center gap-2 rounded-full border border-edge px-3 py-2 text-sm font-semibold text-ink"
        >
          <DietMark dietType="veg" />
          <span className="hidden sm:inline">{strings.vegOnly}</span>
          <span
            aria-hidden="true"
            className={`relative h-4 w-7 rounded-full transition-colors ${vegOnly ? 'bg-veg' : 'bg-edge'}`}
          >
            <span
              className={`absolute top-0.5 h-3 w-3 rounded-full bg-canvas transition-all ${vegOnly ? 'left-3.5' : 'left-0.5'}`}
            />
          </span>
        </button>
      </div>

      {menu.hidden_unsafe_count > 0 && (
        <p className="mt-2 rounded-xl bg-brand-soft px-4 py-2.5 text-[13px] font-semibold text-brand-deep tabular-nums">
          {menu.hidden_unsafe_count} {strings.hiddenUnsafe}
        </p>
      )}
      {actionError && (
        <div className="mt-3">
          <Notice tone="error">{actionError}</Notice>
        </div>
      )}

      {sections.length === 0 ? (
        <p className="mt-6 rounded-2xl bg-strip px-6 py-10 text-center text-[15px] font-medium text-muted">
          {strings.noDishes}
        </p>
      ) : (
        sections.map((section) => {
          const open = !collapsed.has(section.name)
          return (
            <section key={section.name} className="border-b-[16px] border-strip last:border-b-0">
              <h3>
                <button
                  type="button"
                  aria-expanded={open}
                  onClick={() => toggleSection(section.name)}
                  className="flex w-full items-center justify-between py-6 text-left"
                >
                  <span className="text-lg font-extrabold tracking-tight text-ink-strong tabular-nums">
                    {section.name} ({section.dishes.length})
                  </span>
                  <Icon
                    path={ICONS.chevron}
                    className={`h-5 w-5 text-ink transition-transform ${open ? 'rotate-180' : ''}`}
                  />
                </button>
              </h3>
              {open && (
                <ul className="-mt-2 pb-2">
                  {section.dishes.map((dish) => {
                    const quantity = quantities.get(dish.id) ?? 0
                    const orderable = dish.is_available && dish.safe_for_user && !closed
                    const meta = dish.prep_time_min !== null ? `${dish.prep_time_min} ${strings.minutes} ${strings.prep}` : null
                    const tags = [
                      ...dish.allergens.map((allergen) => `${strings.contains} ${allergen.replace('_', ' ')}`),
                      ...dish.blocked_reasons,
                    ]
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
                        meta={meta}
                        tags={tags}
                        muted={!orderable}
                        action={
                          quantity > 0 ? (
                            <QuantityStepper
                              name={dish.name}
                              quantity={quantity}
                              max={MAX_QUANTITY}
                              disabled={pending !== null || closed}
                              onChange={(next) =>
                                void run(dish.id, () => api.setQuantity(token, dish.id, next))
                              }
                            />
                          ) : (
                            <>
                              <Button
                                variant="add"
                                className="w-[120px]"
                                disabled={!orderable || pending !== null}
                                aria-label={`${strings.add} ${dish.name}`}
                                onClick={() => void add(dish, false)}
                              >
                                {strings.add}
                              </Button>
                              {!orderable && (
                                <span className="mt-2 text-center text-[11px] font-semibold text-faint">
                                  {closed
                                    ? closedLabel(restaurant.opens_at, strings.opensAt, strings.closed)
                                    : !dish.is_available
                                      ? strings.unavailable
                                      : strings.notForYou}
                                </span>
                              )}
                            </>
                          )
                        }
                      />
                    )
                  })}
                </ul>
              )}
            </section>
          )
        })
      )}

      {conflictDish && (
        <Dialog
          title={strings.replaceTitle}
          onClose={() => setConflictDish(null)}
          actions={
            <>
              <Button variant="outline" onClick={() => setConflictDish(null)}>
                {strings.replaceNo}
              </Button>
              <Button disabled={pending !== null} onClick={() => void add(conflictDish, true)}>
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
