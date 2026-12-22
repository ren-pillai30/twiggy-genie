import { useState, type FormEvent, type KeyboardEvent } from 'react'
import { ApiError } from '../api/client'
import type { Preferences } from '../api/endpoints'
import type { Diet } from '../api/types'
import { useAuth } from '../auth/context'
import { useLanguage } from '../i18n/context'
import { Button, Chip, Field, Notice, inputClass } from '../components/ui'
import { Wordmark } from '../components/Wordmark'

type Mode = 'guest' | 'login' | 'signup'

const DIETS: { value: Diet; label: string }[] = [
  { value: 'veg', label: 'Veg' },
  { value: 'jain', label: 'Jain' },
  { value: 'eggetarian', label: 'Eggetarian' },
  { value: 'nonveg', label: 'Non-veg' },
]

function PreferenceFields({
  value,
  onChange,
}: {
  value: Preferences
  onChange: (next: Preferences) => void
}) {
  const [allergen, setAllergen] = useState('')

  const addAllergen = () => {
    const term = allergen.trim().toLowerCase()
    if (term && !value.allergens.includes(term) && value.allergens.length < 20) {
      onChange({ ...value, allergens: [...value.allergens, term] })
    }
    setAllergen('')
  }

  const onKey = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'Enter' || event.key === ',') {
      event.preventDefault()
      addAllergen()
    }
  }

  return (
    <div className="space-y-4">
      <fieldset>
        <legend className="mb-2 text-xs font-semibold text-muted">Diet</legend>
        <div className="flex flex-wrap gap-2">
          {DIETS.map((diet) => (
            <Chip key={diet.value} active={value.diet === diet.value} onClick={() => onChange({ ...value, diet: diet.value })}>
              {diet.label}
            </Chip>
          ))}
        </div>
      </fieldset>
      <Field label="Allergies">
        <input
          className={inputClass}
          value={allergen}
          maxLength={40}
          placeholder="peanut, dairy, gluten…"
          onChange={(event) => setAllergen(event.target.value)}
          onKeyDown={onKey}
          onBlur={addAllergen}
        />
      </Field>
      {value.allergens.length > 0 && (
        <ul className="flex flex-wrap gap-2">
          {value.allergens.map((item) => (
            <li key={item}>
              <button
                type="button"
                className="rounded-full bg-strip px-3 py-1 text-xs font-semibold text-ink hover:bg-line"
                onClick={() => onChange({ ...value, allergens: value.allergens.filter((term) => term !== item) })}
                aria-label={`Remove ${item}`}
              >
                {item} ×
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="grid grid-cols-2 gap-3">
        <Field label="City">
          <input
            className={inputClass}
            value={value.city ?? ''}
            maxLength={80}
            onChange={(event) => onChange({ ...value, city: event.target.value || null })}
          />
        </Field>
        <Field label="Budget (₹)">
          <input
            className={inputClass}
            type="number"
            min={0}
            max={100000}
            inputMode="numeric"
            value={value.budget ?? ''}
            onChange={(event) =>
              onChange({ ...value, budget: event.target.value === '' ? null : Math.max(0, Number(event.target.value)) })
            }
          />
        </Field>
      </div>
    </div>
  )
}

export function AuthPage() {
  const { login, signup, continueAsGuest } = useAuth()
  const { strings, language, toggle } = useLanguage()
  const [mode, setMode] = useState<Mode>('guest')
  const [preferences, setPreferences] = useState<Preferences>({
    diet: 'veg',
    allergens: [],
    city: null,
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
      <header className="sticky top-0 z-30 bg-canvas shadow-[var(--shadow-bar)]">
        <div className="mx-auto flex h-16 max-w-[1360px] items-center justify-between px-4 sm:h-[72px] sm:px-6">
          <Wordmark />
          <Button variant="ghost" onClick={toggle}>
            {language === 'en' ? 'Hinglish' : 'English'}
          </Button>
        </div>
      </header>
      <main className="mx-auto grid max-w-[1360px] items-start gap-10 px-4 py-8 sm:px-6 lg:grid-cols-[1fr_440px] lg:py-12">
        <section className="lg:pt-10">
          <h1 className="max-w-xl text-4xl font-extrabold leading-[1.1] tracking-tight text-ink-strong sm:text-5xl">
            {strings.authHeading}
          </h1>
          <p className="mt-4 max-w-lg text-lg text-muted">{strings.tagline}</p>
          <p className="mt-8 max-w-md border-l-4 border-brand pl-4 text-sm font-medium leading-relaxed text-muted">
            {strings.authSubheading}
          </p>
        </section>
        <section className="rounded-2xl border border-line bg-canvas p-6 shadow-[var(--shadow-card)] sm:p-8">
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
            <Button type="submit" className="w-full py-3.5 uppercase tracking-wide" disabled={busy}>
              {mode === 'guest' ? 'Continue as guest' : mode === 'login' ? 'Sign in' : 'Create account'}
            </Button>
          </form>
        </section>
      </main>
    </div>
  )
}
