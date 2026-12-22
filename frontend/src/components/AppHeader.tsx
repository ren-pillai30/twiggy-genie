import { useEffect, useState } from 'react'
import { Link, NavLink } from 'react-router'
import type { UserOut } from '../api/types'
import { useLanguage } from '../i18n/context'
import { profileSummary } from '../profile'
import { CitySwitcher } from './CitySwitcher'
import { ICONS } from './icons'
import { Icon } from './ui'
import { Wordmark } from './Wordmark'

interface AppHeaderProps {
  user: UserOut | null
  cartCount: number
  onLogout: () => void
}

interface NavItem {
  to: string
  label: string
  icon: string
}

const BAR_ITEM =
  'flex h-11 shrink-0 items-center gap-2 whitespace-nowrap rounded-lg px-3 text-[15px] font-semibold transition-[color,transform] duration-150 ease-[var(--ease-snap)] active:scale-95 xl:px-2.5'
const DRAWER_ITEM = 'flex h-12 w-full items-center gap-3 rounded-lg px-3 text-[15px] font-semibold hover:bg-strip'

function tone(isActive: boolean): string {
  return isActive ? 'text-brand' : 'text-ink hover:text-brand'
}

export function AppHeader({ user, cartCount, onLogout }: AppHeaderProps) {
  const { strings, language, toggle } = useLanguage()
  const [open, setOpen] = useState(false)
  const close = () => setOpen(false)
  const nextLanguage = language === 'en' ? 'Hinglish' : 'English'
  const items: NavItem[] = [
    { to: '/', label: strings.explore, icon: ICONS.search },
    { to: '/genie', label: strings.askGenie, icon: ICONS.genie },
    { to: '/group', label: strings.group, icon: ICONS.group },
    { to: '/profile', label: user && !user.is_eval && user.name ? user.name : strings.profile, icon: ICONS.user },
  ]

  useEffect(() => {
    if (!open) {
      return
    }
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setOpen(false)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open])

  return (
    <header className="sticky top-0 z-[45] border-b border-line bg-canvas">
      <div className="mx-auto flex h-[var(--header-h)] max-w-[1360px] items-center justify-between gap-1 px-4 sm:px-6">
        <div className="flex min-w-0 items-center gap-1 sm:gap-4">
          <Link to="/" aria-label="twiggy-genie home" className="shrink-0" onClick={close}>
            <Wordmark />
          </Link>
          {user && <CitySwitcher user={user} />}
        </div>
        <div className="flex shrink-0 items-center">
          <nav aria-label="Primary" className="hidden items-center lg:flex">
            {items.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === '/'}
                aria-label={item.label}
                title={item.label}
                className={({ isActive }) => `${BAR_ITEM} ${tone(isActive)}`}
              >
                <Icon path={item.icon} />
                <span className="hidden max-w-[120px] truncate xl:inline">{item.label}</span>
              </NavLink>
            ))}
            <button type="button" onClick={toggle} aria-label={nextLanguage} title={nextLanguage} className={`${BAR_ITEM} ${tone(false)}`}>
              <Icon path={ICONS.globe} />
              <span className="hidden xl:inline">{nextLanguage}</span>
            </button>
            <button type="button" onClick={onLogout} aria-label={strings.signOut} title={strings.signOut} className={`${BAR_ITEM} ${tone(false)}`}>
              <Icon path={ICONS.logout} />
              <span className="hidden xl:inline">{strings.signOut}</span>
            </button>
          </nav>
          <NavLink
            to="/cart"
            onClick={close}
            aria-label={`${strings.cart} (${cartCount})`}
            className={({ isActive }) => `${BAR_ITEM} max-lg:px-2.5 ${tone(isActive)}`}
          >
            <span className="relative">
              <Icon path={ICONS.cart} className="h-6 w-6" />
              {cartCount > 0 && (
                <span
                  key={cartCount}
                  className="animate-pop absolute -right-2 -top-1.5 flex h-[18px] min-w-[18px] items-center justify-center rounded-full bg-veg px-1 text-[11px] font-extrabold text-white tabular-nums"
                >
                  {cartCount}
                </span>
              )}
            </span>
            <span className="hidden xl:inline">{strings.cart}</span>
          </NavLink>
          <button
            type="button"
            aria-expanded={open}
            aria-controls="nav-drawer"
            aria-label={open ? strings.close : strings.menu}
            onClick={() => setOpen((current) => !current)}
            className="-mr-2.5 flex h-11 w-11 items-center justify-center rounded-lg text-ink active:scale-95 lg:hidden"
          >
            <Icon path={open ? ICONS.close : ICONS.bars} className="h-6 w-6" />
          </button>
        </div>
      </div>
      {open && (
        <div id="nav-drawer" className="absolute inset-x-0 top-full h-[calc(100dvh-var(--header-h))] lg:hidden">
          <div aria-hidden="true" onClick={close} className="animate-fade absolute inset-0 bg-ink/50" />
          <nav
            aria-label="Primary"
            className="animate-drop relative max-h-full overflow-y-auto rounded-b-2xl border-t border-line bg-canvas p-3 sm:px-5"
          >
            {user && <p className="px-3 pb-2 pt-1 text-xs font-semibold text-muted">{profileSummary(user)}</p>}
            {items.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === '/'}
                onClick={close}
                className={({ isActive }) => `${DRAWER_ITEM} ${tone(isActive)}`}
              >
                <Icon path={item.icon} />
                <span className="truncate">{item.label}</span>
              </NavLink>
            ))}
            <button type="button" onClick={toggle} className={`${DRAWER_ITEM} ${tone(false)}`}>
              <Icon path={ICONS.globe} />
              {nextLanguage}
            </button>
            <button type="button" onClick={onLogout} className={`${DRAWER_ITEM} border-t border-line ${tone(false)}`}>
              <Icon path={ICONS.logout} />
              {strings.signOut}
            </button>
          </nav>
        </div>
      )}
    </header>
  )
}
