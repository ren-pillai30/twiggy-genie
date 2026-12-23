import { useState, type FormEvent } from 'react'
import { AuthDialog, type AuthMode } from '../components/AuthDialog'
import { FeatureCard } from '../components/FeatureCard'
import { HeroArt } from '../components/HeroArt'
import { ICONS } from '../components/icons'
import { LanguageToggle } from '../components/LanguageToggle'
import { ThemeToggle } from '../components/ThemeToggle'
import { Icon } from '../components/ui'
import { Wordmark } from '../components/Wordmark'
import { useLanguage } from '../i18n/context'

export interface Destination {
  path: string
  state?: { draft: string }
}

const BAR_FIELD =
  'flex h-14 items-center gap-2.5 rounded-2xl bg-canvas px-4 text-ink shadow-[var(--shadow-card)] focus-within:ring-2 focus-within:ring-ink-strong'
const BAR_INPUT =
  'h-full min-w-0 flex-1 bg-transparent text-base font-medium text-ink placeholder:text-muted focus:outline-none'

export function LandingPage({ onDestination }: { onDestination: (destination: Destination | null) => void }) {
  const { strings } = useLanguage()
  const [city, setCity] = useState('')
  const [query, setQuery] = useState('')
  const [mode, setMode] = useState<AuthMode | null>(null)
  const term = query.trim()

  const open = (next: AuthMode, destination: Destination | null) => {
    onDestination(destination)
    setMode(next)
  }
  const explore = () => open('guest', { path: term ? `/?${new URLSearchParams({ q: term }).toString()}` : '/' })
  const submit = (event: FormEvent) => {
    event.preventDefault()
    explore()
  }

  return (
    <div className="flex min-h-dvh flex-col bg-canvas">
      <header className="sticky top-0 z-30 bg-canvas">
        <div className="mx-auto flex h-[var(--header-h)] max-w-[1360px] items-center justify-between gap-2 px-4 sm:h-18 sm:px-6">
          <Wordmark compact />
          <div className="flex shrink-0 items-center gap-1.5 sm:gap-3">
            <ThemeToggle className="hidden h-11 w-11 justify-center sm:flex" />
            <LanguageToggle compact />
            <button
              type="button"
              onClick={() => open('guest', null)}
              className="h-11 px-1.5 text-sm font-bold text-ink-strong hover:text-brand max-[359px]:hidden sm:px-3 sm:text-[15px]"
            >
              {strings.guest}
            </button>
            <button
              type="button"
              onClick={() => open('login', null)}
              className="h-10 whitespace-nowrap rounded-xl bg-inverse px-3 text-sm font-bold text-white transition-opacity hover:opacity-90 sm:h-11 sm:px-5 sm:text-[15px]"
            >
              {strings.signIn}
            </button>
          </div>
        </div>
      </header>
      <main className="relative flex flex-1 flex-col overflow-hidden bg-hero">
        <HeroArt />
        <div className="relative mx-auto flex w-full max-w-[1120px] flex-1 flex-col px-4 pb-8 pt-10 sm:px-6 sm:pt-14 md:pb-12 lg:pt-20">
          <h1 className="mx-auto max-w-[760px] text-balance text-center text-[42px] font-extrabold leading-[1.05] tracking-tight text-white sm:text-7xl">
            <span className="block">{strings.authHeading}</span> <span className="block">{strings.authHeadingMore}</span>
          </h1>
          <p className="mx-auto mt-4 max-w-[600px] text-balance text-center text-[19px] font-bold leading-snug text-white sm:mt-5 sm:text-xl">
            {strings.landingPitch}
          </p>
          <form
            role="search"
            onSubmit={submit}
            className="mx-auto mt-7 grid w-full max-w-[800px] gap-3 sm:mt-9 md:grid-cols-[240px_minmax(0,1fr)] lg:max-w-[700px] xl:max-w-[800px]"
          >
            <label className={BAR_FIELD}>
              <Icon path={ICONS.pin} className="h-5 w-5 text-hero" />
              <input
                value={city}
                maxLength={80}
                autoComplete="address-level2"
                aria-label={strings.city}
                placeholder={strings.landingCity}
                onChange={(event) => setCity(event.target.value)}
                className={BAR_INPUT}
              />
            </label>
            <div className={`${BAR_FIELD} pr-1.5`}>
              <input
                type="search"
                value={query}
                maxLength={100}
                aria-label={strings.landingSearch}
                placeholder={strings.landingSearch}
                onChange={(event) => setQuery(event.target.value)}
                className={`${BAR_INPUT} text-ellipsis`}
              />
              <button
                type="submit"
                aria-label={strings.search}
                title={strings.search}
                className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl text-ink hover:bg-strip"
              >
                <Icon path={ICONS.search} />
              </button>
            </div>
          </form>
          <div className="mt-auto grid gap-4 pt-10 sm:pt-14 md:grid-cols-3 lg:gap-6">
            <FeatureCard
              title={strings.cardExplore}
              subtitle={strings.cardExploreHint}
              badge={strings.cardExploreBadge}
              icon={ICONS.pin}
              onClick={explore}
            />
            <FeatureCard
              title={strings.cardGenie}
              subtitle={strings.cardGenieHint}
              badge={strings.cardGenieBadge}
              icon={ICONS.genie}
              onClick={() => open('guest', { path: '/genie', ...(term ? { state: { draft: term } } : {}) })}
            />
            <FeatureCard
              title={strings.cardGroup}
              subtitle={strings.cardGroupHint}
              badge={strings.cardGroupBadge}
              icon={ICONS.group}
              onClick={() => open('guest', { path: '/group' })}
            />
          </div>
        </div>
      </main>
      <footer className="mx-auto flex w-full max-w-[1120px] items-center justify-between gap-4 px-4 py-4 text-sm font-medium text-muted sm:justify-center sm:px-6 sm:text-center">
        <p>{strings.authSubheading}</p>
        <ThemeToggle className="h-11 w-11 justify-center sm:hidden" />
      </footer>
      {mode && <AuthDialog initialMode={mode} city={city.trim() || null} onClose={() => setMode(null)} />}
    </div>
  )
}
