import { useEffect, useState } from 'react'
import { api } from '../api/endpoints'
import type { SafetyShield as Shield, UserOut } from '../api/types'
import { useLanguage } from '../i18n/context'
import { ICONS } from './icons'
import { Icon } from './ui'

export function SafetyShield({ token, user }: { token: string; user: UserOut }) {
  const { strings } = useLanguage()
  const [loaded, setLoaded] = useState<{ key: string; shield: Shield } | null>(null)
  const key = JSON.stringify([user.diet, user.allergens, user.city])

  useEffect(() => {
    const abort = new AbortController()
    api
      .safetyShield(token, abort.signal)
      .then((shield) => setLoaded({ key, shield }))
      .catch(() => undefined)
    return () => abort.abort()
  }, [token, key])

  if (loaded?.key !== key) {
    return null
  }
  const { shield } = loaded
  const overlap = shield.diet_count + shield.allergen_count - shield.blocked_count
  return (
    <section
      aria-label={strings.safetyShield}
      className="mb-4 flex items-start gap-3 rounded-2xl border border-line bg-veg-soft p-4 text-sm"
    >
      <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-canvas text-veg-ink">
        <Icon path={ICONS.shield} />
      </span>
      <div className="min-w-0">
        <p className="font-extrabold text-ink-strong tabular-nums">
          {strings.shieldCount.replace('{count}', String(shield.blocked_count))}
        </p>
        <p className="mt-0.5 leading-snug text-muted tabular-nums">
          {(shield.city ? strings.shieldDetailCity : strings.shieldDetail)
            .replace('{checked}', String(shield.checked_count))
            .replace('{city}', () => shield.city ?? '')
            .replace('{diet}', String(shield.diet_count))
            .replace('{allergen}', String(shield.allergen_count))}
          {overlap > 0 && ` ${strings.shieldOverlap.replace('{both}', String(overlap)).replace('{count}', String(shield.blocked_count))}`}
        </p>
      </div>
    </section>
  )
}
