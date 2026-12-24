import { useState, type FormEvent } from 'react'
import { ApiError } from '../api/client'
import type { UserOut } from '../api/types'
import { profileInput, useAuth } from '../auth/context'
import { useLanguage } from '../i18n/context'
import { Dialog } from './Dialog'
import { ICONS } from './icons'
import { Button, Field, Icon, Notice, inputClass } from './ui'

function CityDialog({ user, onClose }: { user: UserOut; onClose: () => void }) {
  const { updateProfile } = useAuth()
  const { strings } = useLanguage()
  const [city, setCity] = useState(user.city ?? '')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const save = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await updateProfile({ ...profileInput(user), city: city.trim() || null })
      onClose()
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : strings.loadFailed)
      setBusy(false)
    }
  }

  return (
    <Dialog
      title={strings.changeCity}
      onClose={onClose}
      actions={
        <>
          <Button variant="outline" onClick={onClose}>
            {strings.cancel}
          </Button>
          <Button type="submit" form="city-form" disabled={busy}>
            {strings.updateCity}
          </Button>
        </>
      }
    >
      <form id="city-form" onSubmit={(event) => void save(event)} className="space-y-3">
        <Field label={strings.city}>
          <input
            autoFocus
            className={inputClass}
            value={city}
            maxLength={80}
            autoComplete="address-level2"
            onChange={(event) => setCity(event.target.value)}
          />
        </Field>
        <p className="text-[13px]">{strings.cityHint}</p>
        {error && <Notice tone="error">{error}</Notice>}
      </form>
    </Dialog>
  )
}

export function CitySwitcher({ user }: { user: UserOut }) {
  const { strings } = useLanguage()
  const [open, setOpen] = useState(false)
  return (
    <>
      <button
        type="button"
        aria-haspopup="dialog"
        aria-label={`${strings.changeCity}: ${user.city ?? strings.anywhere}`}
        title={strings.changeCity}
        onClick={() => setOpen(true)}
        className="flex h-11 min-w-0 items-center gap-1 rounded-lg px-1.5 text-[13px] font-bold text-ink-strong sm:text-sm hover:text-badge"
      >
        <Icon path={ICONS.pin} className="hidden h-4 w-4 text-brand sm:block" />
        <span className="truncate">{user.city ?? strings.anywhere}</span>
        <Icon path={ICONS.chevron} className="h-3.5 w-3.5" />
      </button>
      {open && <CityDialog user={user} onClose={() => setOpen(false)} />}
    </>
  )
}
