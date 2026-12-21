import { useState, type FormEvent, type KeyboardEvent } from 'react'
import { ApiError } from '../api/client'
import type { Preferences } from '../api/endpoints'
import type { Diet } from '../api/types'
import { useAuth } from '../auth/context'
import { useLanguage } from '../i18n/context'
import { Button, Eyebrow, Field, inputClass } from '../components/ui'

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
        <legend className="mb-1.5 font-mono text-[11px] uppercase tracking-[0.18em] text-dim">Diet</legend>
        <div className="grid grid-cols-4 border border-line">
          {DIETS.map((diet) => (
            <button
              key={diet.value}
              type="button"
              aria-pressed={value.diet === diet.value}
              onClick={() => onChange({ ...value, diet: diet.value })}
              className={`py-2 text-sm ${value.diet === diet.value ? 'bg-paper text-ink' : 'text-dim hover:text-paper'}`}
            >
              {diet.label}
            </button>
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
                className="border border-strong px-2 py-0.5 font-mono text-xs hover:border-paper"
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
    <main className="grid min-h-full lg:grid-cols-[1.1fr_1fr]">
      <section className="flex flex-col justify-between border-b border-line p-8 lg:border-b-0 lg:border-r lg:p-14">
        <div className="flex items-center justify-between">
          <Eyebrow>Twiggy · Genie</Eyebrow>
          <Button variant="ghost" onClick={toggle}>
            {language === 'en' ? 'Hinglish' : 'English'}
          </Button>
        </div>
        <div className="py-16">
          <h1 className="font-serif text-6xl italic leading-[0.95] tracking-tight lg:text-8xl">Genie.</h1>
          <p className="mt-6 max-w-md font-serif text-2xl leading-snug text-dim">{strings.tagline}</p>
        </div>
        <p className="max-w-sm font-mono text-[11px] uppercase leading-relaxed tracking-[0.18em] text-faint">
          Diet, allergen and checkout rules are enforced on the server for every order.
        </p>
      </section>
      <section className="flex items-center p-8 lg:p-14">
        <form onSubmit={(event) => void submit(event)} className="w-full max-w-md space-y-6">
          <div className="grid grid-cols-3 border border-line" role="tablist">
            {(['guest', 'login', 'signup'] as const).map((item) => (
              <button
                key={item}
                type="button"
                role="tab"
                aria-selected={mode === item}
                onClick={() => setMode(item)}
                className={`py-2 font-mono text-xs uppercase tracking-[0.18em] ${mode === item ? 'bg-paper text-ink' : 'text-dim hover:text-paper'}`}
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
          {error && (
            <p role="alert" className="border-l-2 border-paper pl-3 text-sm">
              {error}
            </p>
          )}
          <Button type="submit" className="w-full py-3" disabled={busy}>
            {mode === 'guest' ? 'Continue as guest' : mode === 'login' ? 'Sign in' : 'Create account'}
          </Button>
        </form>
      </section>
    </main>
  )
}
