import { useState, type FormEvent } from 'react'
import { ApiError } from '../api/client'
import type { UserOut } from '../api/types'
import { useAuth, type ProfileInput } from '../auth/context'
import { PreferenceFields } from '../components/PreferenceFields'
import { Button, Field, Notice, inputClass } from '../components/ui'
import { useLanguage } from '../i18n/context'

function fromUser(user: UserOut): ProfileInput {
  return {
    name: user.name,
    diet: user.diet,
    allergens: user.allergens,
    city: user.city,
    address: user.address,
    budget: user.budget,
  }
}

export function ProfilePage({ user }: { user: UserOut }) {
  const { updateProfile } = useAuth()
  const { strings } = useLanguage()
  const [draft, setDraft] = useState<ProfileInput>(() => fromUser(user))
  const [status, setStatus] = useState<{ tone: 'normal' | 'error'; text: string } | null>(null)
  const [busy, setBusy] = useState(false)

  const save = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setStatus(null)
    try {
      await updateProfile(draft)
      setStatus({ tone: 'normal', text: strings.profileSaved })
    } catch (caught) {
      setStatus({ tone: 'error', text: caught instanceof ApiError ? caught.message : strings.loadFailed })
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto max-w-[640px] px-4 py-4 sm:px-6 sm:py-5">
      <form
        onSubmit={(event) => void save(event)}
        className="space-y-5 rounded-2xl border border-line bg-canvas p-5 shadow-[var(--shadow-card)] sm:p-6"
      >
        <div>
          <h1 className="text-xl font-extrabold tracking-tight text-ink-strong">{strings.profile}</h1>
          <p className="mt-1 text-sm text-muted">{user.is_eval ? strings.guest : user.email}</p>
        </div>
        <Field label="Name">
          <input
            className={inputClass}
            value={draft.name ?? ''}
            maxLength={100}
            onChange={(event) => setDraft({ ...draft, name: event.target.value || null })}
          />
        </Field>
        <PreferenceFields value={draft} onChange={(next) => setDraft({ ...draft, ...next })} />
        {status && <Notice tone={status.tone}>{status.text}</Notice>}
        <Button type="submit" className="w-full py-3 uppercase tracking-wide" disabled={busy}>
          {strings.saveProfile}
        </Button>
      </form>
    </div>
  )
}
