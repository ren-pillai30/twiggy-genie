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
  return `flex shrink-0 items-center gap-2 whitespace-nowrap rounded-lg px-2 py-2 text-[15px] font-semibold transition-[color,transform] duration-150 ease-[var(--ease-snap)] active:scale-95 xl:px-2.5 ${
    isActive ? 'text-brand' : 'text-ink hover:text-brand'
  }`
}

const DIET_LABELS: Record<UserOut['diet'], string> = {
  veg: 'Veg',
  jain: 'Jain',
  eggetarian: 'Eggetarian',
  nonveg: 'Non-veg',
}

function profileTitle(user: UserOut): string {
  const allergens = user.allergens.length > 0 ? ` · no ${user.allergens.join(', ')}` : ''
  return `${DIET_LABELS[user.diet]}${allergens}`
}

export function AppHeader({ user, cartCount, onLogout }: AppHeaderProps) {
  const { strings, language, toggle } = useLanguage()

  return (
    <header className="sticky top-0 z-30 bg-canvas shadow-[var(--shadow-bar)]">
      <div className="mx-auto flex h-16 max-w-[1360px] items-center justify-between gap-3 px-4 sm:h-[72px] sm:px-6">
        <div className="flex min-w-0 items-center gap-4 sm:gap-6">
          <Link to="/" aria-label="twiggy-genie home" className="shrink-0">
            <Wordmark />
          </Link>
          {user && (
            <div className="hidden shrink-0 items-center gap-2 text-sm md:flex" title={profileTitle(user)}>
              <span className="whitespace-nowrap font-bold text-ink-strong underline decoration-2 underline-offset-[6px]">
                {user.city ?? strings.anywhere}
              </span>
              <span className="whitespace-nowrap rounded-full bg-strip px-2 py-0.5 text-xs font-semibold text-muted">
                {DIET_LABELS[user.diet]}
                {user.allergens.length > 0 ? ` · ${user.allergens.length} allerg${user.allergens.length === 1 ? 'y' : 'ies'}` : ''}
              </span>
            </div>
          )}
        </div>
        <nav aria-label="Primary" className="flex shrink-0 items-center gap-0.5 xl:gap-1">
          <NavLink to="/" end className={navClass}>
            <Icon path={ICONS.search} />
            <span className="hidden xl:inline">{strings.explore}</span>
          </NavLink>
          <NavLink to="/genie" className={navClass}>
            <Icon path={ICONS.genie} />
            <span className="hidden xl:inline">{strings.askGenie}</span>
          </NavLink>
          <NavLink to="/group" className={navClass}>
            <Icon path={ICONS.group} />
            <span className="hidden xl:inline">{strings.group}</span>
          </NavLink>
          <button type="button" onClick={toggle} className={navClass({ isActive: false })}>
            <Icon path={ICONS.globe} />
            <span className="hidden xl:inline">{language === 'en' ? 'Hinglish' : 'English'}</span>
          </button>
          <span className="hidden items-center gap-2 whitespace-nowrap px-2.5 py-2 text-[15px] font-semibold text-ink xl:flex">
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
            <span className="hidden xl:inline">{strings.signOut}</span>
          </button>
          <NavLink to="/cart" className={navClass} aria-label={`${strings.cart} (${cartCount})`}>
            <span
              className={`flex h-[22px] min-w-[22px] items-center justify-center rounded-[5px] border-2 px-1 text-xs font-extrabold tabular-nums ${
                cartCount > 0 ? 'border-veg bg-veg text-white' : 'border-current'
              }`}
            >
              {cartCount}
            </span>
            <span className="hidden xl:inline">{strings.cart}</span>
          </NavLink>
        </nav>
      </div>
    </header>
  )
}
