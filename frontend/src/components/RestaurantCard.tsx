import { Link } from 'react-router'
import type { RestaurantSummary } from '../api/types'
import { rupees } from '../format'
import { useLanguage } from '../i18n/context'
import { StarIcon } from './ui'

const TONES = ['#5B3A29', '#7A4A2A', '#3F4B3A', '#8A3B2C', '#4B4237', '#2F4A45', '#6B5130', '#58423F'] as const

function toneFor(seed: string): string {
  let hash = 0
  for (const char of seed) {
    hash = (hash * 31 + char.charCodeAt(0)) >>> 0
  }
  return TONES[hash % TONES.length] ?? TONES[0]
}

function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((word) => word.charAt(0).toUpperCase())
    .join('')
}

export function RestaurantCard({ restaurant }: { restaurant: RestaurantSummary }) {
  const { strings } = useLanguage()
  const closed = !restaurant.is_open_now
  const highlight = closed
    ? restaurant.open_time
      ? `${strings.closed} · ${strings.opensAt} ${restaurant.open_time}`
      : strings.closed
    : restaurant.min_safe_price !== null
      ? `${rupees(restaurant.min_safe_price)} ${strings.onwards}`
      : `${restaurant.safe_dish_count} ${strings.dishesForYou}`

  return (
    <Link
      to={`/restaurants/${encodeURIComponent(restaurant.id)}`}
      className={`group block rounded-2xl transition-transform duration-200 hover:scale-[0.96] ${closed ? 'opacity-60 grayscale' : ''}`}
    >
      <div
        className="relative h-[170px] overflow-hidden rounded-2xl"
        style={{ backgroundColor: toneFor(restaurant.id) }}
      >
        <span
          aria-hidden="true"
          className="absolute right-4 top-2 select-none text-[88px] font-extrabold leading-none tracking-tighter text-white/15"
        >
          {initials(restaurant.name)}
        </span>
        <span className="absolute left-4 top-4 rounded-md bg-white/90 px-2 py-0.5 text-[11px] font-bold uppercase tracking-wide text-ink-strong">
          {restaurant.cuisines[0] ?? restaurant.city}
        </span>
        <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-[#1b1e24]/90 via-[#1b1e24]/40 to-transparent px-4 pb-2.5 pt-12">
          <p className="truncate text-xl font-extrabold uppercase tracking-tight text-white tabular-nums">{highlight}</p>
        </div>
      </div>
      <div className="px-3 pt-3">
        <h3 className="truncate text-lg font-bold leading-snug tracking-tight text-ink-strong">{restaurant.name}</h3>
        <p className="mt-0.5 flex items-center gap-1 text-base font-semibold text-ink-strong tabular-nums">
          <StarIcon />
          <span>{restaurant.rating.toFixed(1)}</span>
          <span aria-hidden="true" className="px-0.5">
            •
          </span>
          <span>
            {restaurant.eta_minutes} {strings.minutes}
          </span>
        </p>
        <p className="mt-0.5 truncate text-[15px] text-muted">{restaurant.cuisines.join(', ')}</p>
        <p className="truncate text-[15px] text-muted">{restaurant.area ?? restaurant.city}</p>
      </div>
    </Link>
  )
}

export function RestaurantCardSkeleton() {
  return (
    <div aria-hidden="true" className="animate-pulse">
      <div className="h-[170px] rounded-2xl bg-strip" />
      <div className="mt-3 space-y-2 px-3">
        <div className="h-4 w-3/4 rounded bg-strip" />
        <div className="h-4 w-1/2 rounded bg-strip" />
        <div className="h-4 w-2/3 rounded bg-strip" />
      </div>
    </div>
  )
}
