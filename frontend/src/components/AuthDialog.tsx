import { useState, type FormEvent, type KeyboardEvent } from 'react'
import { ApiError } from '../api/client'
import type { Preferences } from '../api/endpoints'
import { useAuth } from '../auth/context'
import { useLanguage } from '../i18n/context'
import { BouncingDotsLoader } from './BouncingDotsLoader'
import { Dialog } from './Dialog'
import { PreferenceFields } from './PreferenceFields'
import { Button, Field, Notice, inputClass } from './ui'

export type AuthMode = 'guest' | 'login' | 'signup'

const MODES = ['guest', 'login', 'signup'] as const
const PANEL_ID = 'auth-panel'

interface AuthDialogProps {
  initialMode: AuthMode
  city: string | null
  onClose: () => void
}

export function AuthDialog({ initialMode, city, onClose }: AuthDialogProps) {
  const { login, signup, continueAsGuest } = useAuth()
  const { strings } = useLanguage()
  const [mode, setMode] = useState<AuthMode>(initialMode)
  const [preferences, setPreferences] = useState<Preferences>({
    diet: 'veg',
    allergens: [],
    city,
    address: null,
    budget: null,
  })
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const onTabKey = (event: KeyboardEvent<HTMLDivElement>) => {
    const step = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0
    const next = MODES[(MODES.indexOf(mode) + step + MODES.length) % MODES.length]
    if (step !== 0 && next) {
      event.preventDefault()
      setMode(next)
      event.currentTarget.querySelector<HTMLElement>(`#auth-tab-${next}`)?.focus()
    }
  }

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      if (mode === 'guest') {
        await continueAsGuest(preferences)
      } else if (mode === 'login') {
        await login(email, password, city)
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
    <Dialog title={strings.authTitle} onClose={onClose}>
      <form onSubmit={(event) => void submit(event)} className="space-y-6">
        <div className="flex gap-6 border-b border-line" role="tablist" aria-label={strings.authTitle} onKeyDown={onTabKey}>
          {MODES.map((item) => (
            <button
              key={item}
              type="button"
              role="tab"
              id={`auth-tab-${item}`}
              aria-controls={PANEL_ID}
              tabIndex={mode === item ? 0 : -1}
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
        <div id={PANEL_ID} role="tabpanel" aria-labelledby={`auth-tab-${mode}`} className="space-y-6">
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
        </div>
        {error && <Notice tone="error">{error}</Notice>}
        {busy && <BouncingDotsLoader compact />}
        <Button type="submit" className="w-full py-3.5 uppercase tracking-wide" disabled={busy}>
          {mode === 'guest' ? 'Continue as guest' : mode === 'login' ? 'Sign in' : 'Create account'}
        </Button>
      </form>
    </Dialog>
  )
}
