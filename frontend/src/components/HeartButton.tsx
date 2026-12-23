import { useFavorites } from '../favorites'
import { useLanguage } from '../i18n/context'
import { ICONS } from './icons'
import { Icon } from './ui'

interface HeartButtonProps {
  restaurantId: string
  name: string
  className?: string
}

export function HeartButton({ restaurantId, name, className = '' }: HeartButtonProps) {
  const { strings } = useLanguage()
  const { ids, ready, toggle } = useFavorites()
  const saved = ids.has(restaurantId)
  return (
    <button
      type="button"
      aria-pressed={saved}
      aria-label={`${strings.favorite}: ${name}`}
      title={saved ? strings.unsaveFavorite : strings.saveFavorite}
      disabled={!ready}
      onClick={() => void toggle(restaurantId)}
      className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-full border border-line bg-canvas transition-[color,transform] duration-150 active:scale-90 ${
        saved ? 'text-alert' : 'text-muted hover:text-alert'
      } ${className}`}
    >
      <Icon key={String(saved)} path={ICONS.heart} className={`h-5 w-5 ${saved ? 'animate-pop fill-current' : 'fill-none'}`} />
    </button>
  )
}
