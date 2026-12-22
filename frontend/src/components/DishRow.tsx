import type { ReactNode } from 'react'
import { rupees } from '../format'
import { DietMark, StarIcon } from './ui'

interface DishRowProps {
  name: string
  price: number
  dietType: string
  isJain: boolean
  description: string | null
  rating?: number | null
  meta?: string | null
  tags?: string[]
  muted?: boolean
  flagged?: string | null
  action: ReactNode
}

export function DishRow({
  name,
  price,
  dietType,
  isJain,
  description,
  rating = null,
  meta = null,
  tags = [],
  muted = false,
  flagged = null,
  action,
}: DishRowProps) {
  return (
    <li className="flex gap-4 border-b border-line py-6 last:border-b-0 sm:gap-8">
      <div className={`min-w-0 flex-1 ${muted ? 'opacity-55' : ''}`}>
        <div className="flex items-center gap-2">
          <DietMark dietType={dietType} />
          {isJain && (
            <span className="rounded bg-veg-soft px-1.5 py-px text-[10px] font-bold uppercase tracking-wide text-veg">
              Jain
            </span>
          )}
        </div>
        <h4 className="mt-1.5 break-words text-lg font-bold leading-snug text-ink">{name}</h4>
        <p className="mt-0.5 text-base font-semibold text-ink tabular-nums">{rupees(price)}</p>
        {(rating !== null || meta) && (
          <p className="mt-2 flex items-center gap-1.5 text-[13px] font-semibold text-muted tabular-nums">
            {rating !== null && (
              <>
                <StarIcon className="h-3.5 w-3.5" />
                <span className="text-veg">{rating.toFixed(1)}</span>
              </>
            )}
            {rating !== null && meta && <span aria-hidden="true">•</span>}
            {meta && <span>{meta}</span>}
          </p>
        )}
        {description && (
          <p className="mt-2 line-clamp-2 break-words text-[15px] leading-relaxed text-muted">{description}</p>
        )}
        {flagged && <p className="mt-1 text-xs font-semibold text-faint">{flagged}</p>}
        {tags.length > 0 && (
          <ul className="mt-2.5 flex flex-wrap gap-1.5">
            {tags.map((tag) => (
              <li key={tag} className="rounded-md bg-strip px-2 py-0.5 text-[11px] font-semibold text-muted">
                {tag}
              </li>
            ))}
          </ul>
        )}
      </div>
      <div className="flex w-[118px] shrink-0 flex-col items-center justify-center sm:w-[156px]">{action}</div>
    </li>
  )
}
