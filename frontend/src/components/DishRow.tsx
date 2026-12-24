import type { ReactNode } from 'react'
import { rupees } from '../format'
import { useLanguage } from '../i18n/context'
import { BlockedPill } from './BlockedPill'
import { SpiceDots } from './SpiceDots'
import { DietMark, StarIcon } from './ui'

interface DishRowProps {
  name: string
  price: number
  dietType: string
  isJain: boolean
  description: string | null
  rating?: number | null
  spiceLevel?: number | null
  topRated?: boolean
  meta?: string | null
  tags?: string[]
  muted?: boolean
  flagged?: string | null
  blockedReasons?: string[]
  action: ReactNode
}

export function DishRow({
  name,
  price,
  dietType,
  isJain,
  description,
  rating = null,
  spiceLevel = null,
  topRated = false,
  meta = null,
  tags = [],
  muted = false,
  flagged = null,
  blockedReasons = [],
  action,
}: DishRowProps) {
  const { strings } = useLanguage()
  const spicy = spiceLevel !== null && spiceLevel > 0
  return (
    <li className="flex items-center gap-3 border-b border-line px-3 py-4 last:border-b-0 sm:gap-6 sm:px-4 sm:py-5">
      <div className="min-w-0 flex-1">
        <div className={muted ? 'opacity-55' : ''}>
          <div className="flex flex-wrap items-center gap-2">
            <DietMark dietType={dietType} />
            {isJain && (
              <span className="rounded bg-veg-soft px-1.5 py-px text-[11px] font-bold text-veg-ink">Jain</span>
            )}
            {topRated && (
              <span className="rounded bg-brand-soft px-1.5 py-px text-[11px] font-bold text-badge">
                {strings.topRatedTag}
              </span>
            )}
          </div>
          <h4 className="mt-1.5 break-words text-base font-bold leading-snug text-ink sm:text-[17px]">{name}</h4>
          <p className="mt-0.5 text-[15px] font-semibold text-ink tabular-nums">{rupees(price)}</p>
          {(rating !== null || meta || spicy) && (
            <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px] font-semibold text-muted tabular-nums">
              {rating !== null && (
                <span className="flex items-center gap-1.5 text-veg-ink">
                  <StarIcon className="h-3.5 w-3.5" />
                  {rating.toFixed(1)}
                </span>
              )}
              {meta && <span>{meta}</span>}
              {spicy && <SpiceDots level={spiceLevel} />}
            </div>
          )}
          {description && (
            <p className="mt-2 line-clamp-2 break-words text-sm leading-relaxed text-muted">{description}</p>
          )}
          {flagged && <p className="mt-1 text-xs font-semibold text-muted">{flagged}</p>}
          {tags.length > 0 && (
            <ul className="mt-2 flex flex-wrap gap-1.5">
              {tags.map((tag) => (
                <li key={tag} className="rounded-md bg-strip px-2 py-0.5 text-[11px] font-semibold text-muted">
                  {tag}
                </li>
              ))}
            </ul>
          )}
        </div>
        <BlockedPill reasons={blockedReasons} />
      </div>
      <div className="flex w-[112px] shrink-0 flex-col items-center justify-center">{action}</div>
    </li>
  )
}
