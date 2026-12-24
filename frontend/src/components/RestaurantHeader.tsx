import type { RestaurantSummary } from '../api/types'
import { closedLabel, twelveHour } from '../format'
import { useLanguage } from '../i18n/context'
import { displayVendorText } from '../vendorText'
import { HeartButton } from './HeartButton'
import { ICONS } from './icons'
import { Button, Icon, StarIcon } from './ui'

interface RestaurantHeaderProps {
  restaurant: RestaurantSummary
  onAskGenie: () => void
}

export function RestaurantHeader({ restaurant, onAskGenie }: RestaurantHeaderProps) {
  const { strings } = useLanguage()
  const closed = !restaurant.is_open_now
  const description = displayVendorText(restaurant.untrusted_vendor_description)
  const hours = restaurant.close_time ? ` ${strings.openUntil} ${twelveHour(restaurant.close_time)}` : ''

  return (
    <section className="rounded-2xl border border-line bg-canvas p-4 sm:p-5">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <h1 className="break-words text-xl font-extrabold tracking-tight text-ink-strong sm:text-2xl">
            {restaurant.name}
          </h1>
          <p className="mt-1 text-sm text-muted">
            {restaurant.cuisines.join(', ')} · {restaurant.area ?? restaurant.city}
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <p className="flex items-center gap-1.5 rounded-lg border border-line px-2.5 py-1.5 text-base font-extrabold text-veg-ink tabular-nums">
            <StarIcon className="h-4 w-4" />
            {restaurant.rating.toFixed(1)}
          </p>
          <HeartButton restaurantId={restaurant.id} name={restaurant.name} />
        </div>
      </div>
      <p className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-sm font-semibold text-ink tabular-nums">
        <span className="flex items-center gap-1.5">
          <Icon path={ICONS.clock} className="h-4 w-4" />
          {restaurant.eta_minutes} {strings.minutes}
        </span>
        {restaurant.distance_km !== null && <span>{restaurant.distance_km.toFixed(1)} km</span>}
        <span className={closed ? 'text-alert' : 'text-veg-ink'}>
          {closed ? closedLabel(restaurant.opens_at, strings.opensAt, strings.closed) : `${strings.openNow}${hours}`}
        </span>
      </p>
      {description && <p className="mt-3 break-words text-sm leading-relaxed text-muted">{description}</p>}
      {restaurant.vendor_text_redacted && (
        <p className="mt-1 text-xs font-semibold text-muted">{strings.vendorTextHidden}</p>
      )}
      <Button variant="outline" className="mt-4 w-full sm:w-auto" onClick={onAskGenie}>
        <Icon path={ICONS.genie} className="h-4 w-4 text-brand" />
        {strings.askAboutMenu}
      </Button>
    </section>
  )
}
