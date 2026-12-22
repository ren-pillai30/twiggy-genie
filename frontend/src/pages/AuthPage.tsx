import { useState, type FormEvent } from 'react'
import { ApiError } from '../api/client'
import type { Preferences } from '../api/endpoints'
import { useAuth } from '../auth/context'
import { useLanguage } from '../i18n/context'
import { BouncingDotsLoader } from '../components/BouncingDotsLoader'
import { LanguageToggle } from '../components/LanguageToggle'
import { PreferenceFields } from '../components/PreferenceFields'
import { ThemeToggle } from '../components/ThemeToggle'
import { Button, Field, Notice, inputClass } from '../components/ui'
import { Wordmark } from '../components/Wordmark'

type Mode = 'guest' | 'login' | 'signup'

export function AuthPage() {
  const { login, signup, continueAsGuest } = useAuth()
  const { strings } = useLanguage()
  const [mode, setMode] = useState<Mode>('guest')
  const [preferences, setPreferences] = useState<Preferences>({
    diet: 'veg',
    allergens: [],
    city: null,
    address: null,
    budget: null,
  })
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      if (mode === 'guest') {
        await continueAsGuest(preferences)
      } else if (mode === 'login') {
        await login(email, password)
      } else {
        await signup({ ...preferences, email, password, name: name.trim() || null })
      }
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Could not reach the server.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="min-h-full bg-canvas">
      <header className="sticky top-0 z-30 border-b border-line bg-canvas">
        <div className="mx-auto flex h-[var(--header-h)] max-w-[1360px] items-center justify-between px-4 sm:px-6">
          <Wordmark />
          <div className="flex items-center gap-1">
            <LanguageToggle compact />
            <ThemeToggle className="-mr-2.5 h-11 w-11 justify-center" />
          </div>
        </div>
      </header>
      <main className="mx-auto grid max-w-[1360px] items-start gap-6 px-4 py-6 sm:px-6 sm:py-8 lg:grid-cols-[1fr_440px] lg:gap-10 lg:py-12">
        <section className="lg:pt-10">
          <h1 className="max-w-xl text-3xl font-extrabold leading-[1.1] tracking-tight text-ink-strong sm:text-5xl">
            {strings.authHeading}
          </h1>
          <p className="mt-4 max-w-lg text-lg text-muted">{strings.tagline}</p>
          <p className="mt-5 max-w-md sm:mt-8 border-l-4 border-brand pl-4 text-sm font-medium leading-relaxed text-muted">
            {strings.authSubheading}
          </p>
        </section>
        <section className="rounded-2xl border border-line bg-canvas p-4 shadow-[var(--shadow-card)] sm:p-8">
          <form onSubmit={(event) => void submit(event)} className="space-y-6">
            <div className="flex gap-6 border-b border-line" role="tablist">
              {(['guest', 'login', 'signup'] as const).map((item) => (
                <button
                  key={item}
                  type="button"
                  role="tab"
                  aria-selected={mode === item}
                  onClick={() => setMode(item)}
                  className={`-mb-px border-b-2 pb-3 text-[15px] font-bold transition-colors ${
                    mode === item ? 'border-brand text-ink-strong' : 'border-transparent text-faint hover:text-ink'
                  }`}
                >
                  {item === 'guest' ? 'Guest' : item === 'login' ? 'Sign in' : 'Sign up'}
                </button>
              ))}
            </div>
            {mode !== 'guest' && (
              <div className="space-y-4">
                {mode === 'signup' && (
                  <Field label="Name">
                    <input className={inputClass} value={name} maxLength={100} onChange={(event) => setName(event.target.value)} />
                  </Field>
                )}
                <Field label="Email">
                  <input
                    className={inputClass}
                    type="email"
                    required
                    autoComplete="email"
                    value={email}
                    maxLength={254}
                    onChange={(event) => setEmail(event.target.value)}
                  />
                </Field>
                <Field label="Password">
                  <input
                    className={inputClass}
                    type="password"
                    required
                    minLength={mode === 'signup' ? 8 : 1}
                    maxLength={72}
                    autoComplete={mode === 'signup' ? 'new-password' : 'current-password'}
                    value={password}
                    onChange={(event) => setPassword(event.target.value)}
                  />
                </Field>
              </div>
            )}
            {mode !== 'login' && <PreferenceFields value={preferences} onChange={setPreferences} />}
            {error && <Notice tone="error">{error}</Notice>}
            {busy && <BouncingDotsLoader compact />}
            <Button type="submit" className="w-full py-3.5 uppercase tracking-wide" disabled={busy}>
              {mode === 'guest' ? 'Continue as guest' : mode === 'login' ? 'Sign in' : 'Create account'}
            </Button>
          </form>
        </section>
      </main>
    </div>
  )
}
