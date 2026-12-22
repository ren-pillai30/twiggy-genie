import { useLanguage } from '../i18n/context'
import { useTheme } from '../theme/context'
import { ICONS } from './icons'
import { Icon } from './ui'

export function ThemeToggle({ showLabel = false, className = '' }: { showLabel?: boolean; className?: string }) {
  const { strings } = useLanguage()
  const { theme, setTheme } = useTheme()
  const next = theme === 'dark' ? 'light' : 'dark'
  const label = next === 'dark' ? strings.useDarkMode : strings.useLightMode
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      onClick={() => setTheme(next)}
      className={`flex shrink-0 items-center text-ink hover:text-brand ${className}`}
    >
      <Icon path={next === 'dark' ? ICONS.moon : ICONS.sun} />
      {showLabel && label}
    </button>
  )
}
