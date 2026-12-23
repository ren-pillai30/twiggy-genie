import { useEffect, useMemo, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import { ApiError } from '../api/client'
import { api, type RestaurantQuery } from '../api/endpoints'
import type { CartView, Diet, RestaurantSummary, UserOut } from '../api/types'
import { BouncingDotsLoader } from '../components/BouncingDotsLoader'
import { ComboBuilder } from '../components/ComboBuilder'
import { RestaurantCard } from '../components/RestaurantCard'
import { SuggestionBanner } from '../components/SuggestionBanner'
import { UsualStrip } from '../components/UsualStrip'
import { ICONS } from '../components/icons'
import { Button, Chip, Icon, Notice } from '../components/ui'
import { useFavorites } from '../favorites'
import { twelveHour } from '../format'
import { useDebounced } from '../hooks/useDebounced'
import { useLanguage } from '../i18n/context'

type Sort = 'relevance' | 'rating' | 'eta' | 'price'

const ALLERGEN_FILTERS = ['peanut', 'dairy', 'gluten', 'tree_nut', 'soy'] as const
const TOP_RATED = 4
const BUDGET_CAP = 300
const SEARCH_DEBOUNCE_MS = 300
const RESULT_LIMIT = 50
const SEARCH_MAX_CHARS = 100
const FAST_ETA = 60
const STAGGER_MS = 20
const STAGGER_STEPS = 5

const SORTERS: Record<Exclude<Sort, 'relevance'>, (a: RestaurantSummary, b: RestaurantSummary) => number> = {
  rating: (a, b) => b.rating - a.rating,
  eta: (a, b) => a.eta_minutes - b.eta_minutes,
  price: (a, b) => (a.min_safe_price ?? Number.MAX_VALUE) - (b.min_safe_price ?? Number.MAX_VALUE),
}

interface Filters {
  openNow: boolean
  topRated: boolean
  budget: boolean
  fast: boolean
  favorites: boolean
  diet: Diet | null
  allergens: string[]
}

interface SearchResult {
  key: string
  restaurants: RestaurantSummary[] | null
  city: string | null
  openingTimes: string[]
  error: string | null
}

function openingTimes(restaurants: RestaurantSummary[]): string[] {
  const times = new Set(restaurants.flatMap((restaurant) => (restaurant.opens_at ? [restaurant.opens_at] : [])))
  return [...times].sort()
}

const INITIAL_FILTERS: Filters = {
  openNow: false,
  topRated: false,
  budget: false,
  fast: false,
  favorites: false,
  diet: null,
  allergens: [],
}

function toQuery(query: string, filters: Filters): RestaurantQuery {
  return {
    query,
    diet: filters.diet,
    excludeAllergens: filters.allergens,
    minRating: filters.topRated ? TOP_RATED : null,
    maxPrice: filters.budget ? BUDGET_CAP : null,
    openNow: filters.openNow,
    favoritesOnly: filters.favorites,
    maxEta: filters.fast ? FAST_ETA : null,
    limit: RESULT_LIMIT,
  }
}

interface DiscoverPageProps {
  token: string
  user: UserOut | null
  onCart: (cart: CartView) => void
}

export function DiscoverPage({ token, user, onCart }: DiscoverPageProps) {
  const { strings } = useLanguage()
  const { ids: favoriteIds } = useFavorites()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const [search, setSearch] = useState(() => (params.get('q') ?? '').slice(0, SEARCH_MAX_CHARS))
  const [filters, setFilters] = useState<Filters>(INITIAL_FILTERS)
  const [sort, setSort] = useState<Sort>('relevance')
  const [result, setResult] = useState<SearchResult | null>(null)
  const [attempt, setAttempt] = useState(0)
  const query = useDebounced(search, SEARCH_DEBOUNCE_MS)
  const request = useMemo(() => toQuery(query, filters), [query, filters])
  const requestKey = `${JSON.stringify(request)}#${user?.city ?? ''}#${attempt}`
  const current = result?.key === requestKey ? result : null
  const restaurants = current?.restaurants ?? null
  const error = current?.error ?? null
  const city = current?.city ?? user?.city ?? null
  const hours = (current?.openingTimes ?? []).map(twelveHour)
  const narrowed = search.trim() !== '' || JSON.stringify(filters) !== JSON.stringify(INITIAL_FILTERS)
  const changeSearch = (value: string) => {
    setSearch(value)
    if (params.has('q')) {
      setParams({}, { replace: true })
    }
  }
  const resetFilters = () => {
    changeSearch('')
    setFilters(INITIAL_FILTERS)
  }

  useEffect(() => {
    const abort = new AbortController()
    api
      .searchRestaurants(token, request, abort.signal)
      .then(async (response) => {
        const needsHours = request.openNow && response.restaurants.length === 0
        const fallback = needsHours
          ? await api.searchRestaurants(token, { ...request, openNow: false }, abort.signal)
          : null
        setResult({
          key: requestKey,
          restaurants: response.restaurants,
          city: response.applied_city,
          openingTimes: fallback ? openingTimes(fallback.restaurants) : [],
          error: null,
        })
      })
      .catch((caught: unknown) => {
        if (!abort.signal.aborted) {
          setResult({
            key: requestKey,
            restaurants: null,
            city: null,
            openingTimes: [],
            error: caught instanceof ApiError ? caught.message : strings.loadFailed,
          })
        }
      })
    return () => abort.abort()
  }, [token, request, requestKey, strings.loadFailed])

  const sorted = useMemo(() => {
    if (!restaurants) {
      return null
    }
    const shown = filters.favorites ? restaurants.filter((item) => favoriteIds.has(item.id)) : restaurants
    return sort === 'relevance' ? shown : [...shown].sort(SORTERS[sort])
  }, [restaurants, sort, filters.favorites, favoriteIds])

  const strictDiet = user?.diet === 'veg' || user?.diet === 'jain'
  const extraAllergens = ALLERGEN_FILTERS.filter((item) => !user?.allergens.includes(item))
  const toggle = (key: 'openNow' | 'topRated' | 'budget' | 'fast' | 'favorites') => setFilters((current) => ({ ...current, [key]: !current[key] }))
  const toggleDiet = (diet: Diet) =>
    setFilters((current) => ({ ...current, diet: current.diet === diet ? null : diet }))
  const toggleAllergen = (allergen: string) =>
    setFilters((current) => ({
      ...current,
      allergens: current.allergens.includes(allergen)
        ? current.allergens.filter((item) => item !== allergen)
        : [...current.allergens, allergen],
    }))

  return (
    <div className="mx-auto max-w-[1360px] px-4 pb-24 pt-4 sm:px-6 sm:pt-6 xl:pb-8">
      <label className="relative block">
        <span className="sr-only">{strings.searchPlaceholder}</span>
        <input
          type="search"
          value={search}
          maxLength={SEARCH_MAX_CHARS}
          onChange={(event) => changeSearch(event.target.value)}
          placeholder={strings.searchPlaceholder}
          className="h-11 w-full rounded-xl border border-edge bg-canvas pl-4 pr-12 text-base font-medium text-ink placeholder:text-faint focus:border-brand focus:outline-none sm:text-[15px]"
        />
        <span className="pointer-events-none absolute right-4 top-1/2 -translate-y-1/2 text-muted">
          <Icon path={ICONS.search} />
        </span>
      </label>

      {!search.trim() && (
        <>
          <SuggestionBanner token={token} city={user?.city ?? null} onPick={changeSearch} />
          <ComboBuilder token={token} budget={user?.budget ?? null} onCart={onCart} />
          <UsualStrip token={token} city={user?.city ?? null} onCart={onCart} />
        </>
      )}

      <h1 className="mt-5 text-xl font-extrabold tracking-tight text-ink-strong sm:text-2xl">
        {strings.restaurantsHeading}
        {city ? ` in ${city}` : ''}
      </h1>

      <div className="scrollbar-none fade-right -mx-4 mt-3 flex gap-2 overflow-x-auto px-4 pb-1 pr-12 sm:mx-0 sm:pl-0">
        <label className="relative inline-flex shrink-0 items-center">
          <span className="sr-only">Sort</span>
          <select
            value={sort}
            onChange={(event) => setSort(event.target.value as Sort)}
            className={`h-full appearance-none rounded-full border py-2 pl-3.5 pr-8 text-sm font-medium text-ink transition-[background-color,border-color] duration-[120ms] focus:outline-none ${
              sort === 'relevance' ? 'border-edge bg-canvas' : 'border-ink bg-strip'
            }`}
          >
            <option value="relevance">{strings.sortRelevance}</option>
            <option value="rating">{strings.sortRating}</option>
            <option value="eta">{strings.sortEta}</option>
            <option value="price">{strings.sortPrice}</option>
          </select>
          <span className="pointer-events-none absolute right-2.5 text-muted">
            <Icon path={ICONS.chevron} className="h-4 w-4" />
          </span>
        </label>
        <Chip active={filters.favorites} onClick={() => toggle('favorites')}>
          <Icon path={ICONS.heart} className={`h-4 w-4 text-alert ${filters.favorites ? 'fill-current' : 'fill-none'}`} />
          {strings.favorites}
        </Chip>
        <Chip active={filters.openNow} onClick={() => toggle('openNow')}>
          {strings.openNow}
        </Chip>
        <Chip active={filters.fast} onClick={() => toggle('fast')}>
          {strings.fastDelivery}
        </Chip>
        <Chip active={filters.topRated} onClick={() => toggle('topRated')}>
          {strings.topRated}
        </Chip>
        {!strictDiet && (
          <Chip active={filters.diet === 'veg'} onClick={() => toggleDiet('veg')}>
            {strings.pureVeg}
          </Chip>
        )}
        {user?.diet !== 'jain' && (
          <Chip active={filters.diet === 'jain'} onClick={() => toggleDiet('jain')}>
            {strings.jainOnly}
          </Chip>
        )}
        <Chip active={filters.budget} onClick={() => toggle('budget')}>
          {strings.budgetPick}
        </Chip>
        {extraAllergens.map((allergen) => (
          <Chip key={allergen} active={filters.allergens.includes(allergen)} onClick={() => toggleAllergen(allergen)}>
            {strings.noAllergen} {allergen.replace('_', ' ')}
          </Chip>
        ))}
      </div>

      <div className="mt-5">
        {error ? (
          <div className="max-w-md space-y-3">
            <Notice tone="error">{error}</Notice>
            <Button variant="outline" onClick={() => setAttempt((count) => count + 1)}>
              {strings.retry}
            </Button>
          </div>
        ) : sorted === null ? (
          <BouncingDotsLoader className="py-20" />
        ) : sorted.length === 0 && filters.favorites ? (
          <div className="flex flex-col items-center gap-4 rounded-2xl bg-strip px-6 py-10 text-center">
            <p className="text-[15px] font-medium text-muted">
              {favoriteIds.size === 0 ? strings.noFavorites : strings.noFavoritesMatch}
            </p>
            <Button variant="outline" onClick={resetFilters}>
              {strings.clearFilters}
            </Button>
          </div>
        ) : sorted.length === 0 && filters.openNow ? (
          <div className="flex flex-col items-center gap-4 rounded-2xl bg-strip px-6 py-10 text-center">
            <p className="text-[15px] font-bold text-ink-strong">{strings.noneOpenNow}</p>
            {hours.length > 0 && (
              <p className="text-[15px] font-medium text-muted tabular-nums">
                {strings.opensLater} {hours.join(` ${strings.or} `)} IST.
              </p>
            )}
            <Button variant="outline" onClick={() => toggle('openNow')}>
              {strings.turnOffOpenNow}
            </Button>
          </div>
        ) : sorted.length === 0 ? (
          <div className="flex flex-col items-center gap-4 rounded-2xl bg-strip px-6 py-10 text-center">
            <p className="text-[15px] font-medium text-muted">
              {narrowed ? strings.noRestaurants : `${strings.noRestaurantsInCity}${city ? ` (${city})` : ''}.`}
            </p>
            {narrowed && (
              <Button variant="outline" onClick={resetFilters}>
                {strings.clearFilters}
              </Button>
            )}
            {search.trim() && (
              <Button onClick={() => void navigate('/genie', { state: { draft: search.trim() } })}>
                <Icon path={ICONS.genie} />
                {strings.askGenie}
              </Button>
            )}
          </div>
        ) : (
          <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2 sm:gap-5 lg:grid-cols-3 xl:grid-cols-4">
            {sorted.map((restaurant, index) => (
              <li
                key={restaurant.id}
                className="animate-rise"
                style={{ animationDelay: `${Math.min(index, STAGGER_STEPS) * STAGGER_MS}ms` }}
              >
                <RestaurantCard restaurant={restaurant} />
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}
