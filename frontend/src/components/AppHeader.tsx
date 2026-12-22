import { Link, NavLink } from 'react-router'
import type { UserOut } from '../api/types'
import { useLanguage } from '../i18n/context'
import { ICONS } from './icons'
import { Icon } from './ui'
import { Wordmark } from './Wordmark'

interface AppHeaderProps {
  user: UserOut | null
  cartCount: number
  onLogout: () => void
}

function navClass({ isActive }: { isActive: boolean }): string {
  return `flex items-center gap-2.5 rounded-lg px-2 py-2 text-[15px] font-semibold transition-colors sm:px-3 ${
    isActive ? 'text-brand' : 'text-ink hover:text-brand'
  }`
}

function profileSummary(user: UserOut): string {
  const parts: string[] = [user.diet]
  if (user.allergens.length > 0) {
    parts.push(`no ${user.allergens.join(', ')}`)
  }
  return parts.join(' · ')
}

export function AppHeader({ user, cartCount, onLogout }: AppHeaderProps) {
  const { strings, language, toggle } = useLanguage()

  return (
    <header className="sticky top-0 z-30 bg-canvas shadow-[var(--shadow-bar)]">
      <div className="mx-auto flex h-16 max-w-[1200px] items-center justify-between gap-3 px-4 sm:h-20 sm:px-6">
        <div className="flex min-w-0 items-center gap-4 sm:gap-8">
          <Link to="/" aria-label="twiggy-genie home" className="shrink-0">
            <Wordmark />
          </Link>
          {user && (
            <div className="hidden min-w-0 items-center gap-2 text-sm md:flex">
              <span className="font-bold text-ink-strong underline decoration-2 underline-offset-[6px]">
                {user.city ?? strings.anywhere}
              </span>
              <span className="truncate text-muted">{profileSummary(user)}</span>
            </div>
          )}
        </div>
        <nav aria-label="Primary" className="flex items-center gap-0.5 sm:gap-2">
          <NavLink to="/" end className={navClass}>
            <Icon path={ICONS.search} />
            <span className="hidden lg:inline">{strings.explore}</span>
          </NavLink>
          <NavLink to="/genie" className={navClass}>
            <Icon path={ICONS.genie} />
            <span className="hidden lg:inline">{strings.askGenie}</span>
          </NavLink>
          <NavLink to="/group" className={navClass}>
            <Icon path={ICONS.group} />
            <span className="hidden lg:inline">{strings.group}</span>
          </NavLink>
          <button type="button" onClick={toggle} className={navClass({ isActive: false })}>
            <Icon path={ICONS.globe} />
            <span className="hidden lg:inline">{language === 'en' ? 'Hinglish' : 'English'}</span>
          </button>
          <span className="hidden items-center gap-2.5 px-3 py-2 text-[15px] font-semibold text-ink xl:flex">
            <Icon path={ICONS.user} />
            <span className="max-w-[120px] truncate">
              {user && !user.is_eval && user.name ? user.name : strings.guest}
            </span>
          </span>
          <button
            type="button"
            onClick={onLogout}
            className={navClass({ isActive: false })}
            title={strings.signOut}
            aria-label={strings.signOut}
          >
            <Icon path={ICONS.logout} />
            <span className="hidden lg:inline">{strings.signOut}</span>
          </button>
          <NavLink to="/cart" className={navClass} aria-label={`${strings.cart} (${cartCount})`}>
            <span
              className={`flex h-[22px] min-w-[22px] items-center justify-center rounded-[5px] border-2 px-1 text-xs font-extrabold tabular-nums ${
                cartCount > 0 ? 'border-veg bg-veg text-white' : 'border-current'
              }`}
            >
              {cartCount}
            </span>
            <span className="hidden lg:inline">{strings.cart}</span>
          </NavLink>
        </nav>
      </div>
    </header>
  )
}
