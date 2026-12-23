import { Link } from 'react-router'
import type { UserOut } from '../api/types'
import { useLanguage } from '../i18n/context'
import { DIET_LABELS, allergenLabel } from '../profile'

export function SafetyCard({ user, blockedCount }: { user: UserOut; blockedCount: number }) {
  const { strings } = useLanguage()
  return (
    <section className="rounded-xl border border-line p-3.5 text-[13px]" aria-label={strings.safetyProfile}>
      <div className="flex items-center justify-between gap-2">
        <h2 className="font-bold text-ink-strong">{strings.safetyProfile}</h2>
        <Link to="/profile" className="font-bold text-brand-deep hover:underline">
          {strings.edit}
        </Link>
      </div>
      <ul className="mt-2.5 flex flex-wrap gap-1.5">
        <li className="rounded-md bg-veg-soft px-2 py-0.5 font-semibold text-veg">{DIET_LABELS[user.diet]}</li>
        {user.allergens.map((allergen) => (
          <li key={allergen} className="rounded-md bg-alert-soft px-2 py-0.5 font-semibold text-alert">
            {strings.noAllergen} {allergenLabel(allergen)}
          </li>
        ))}
      </ul>
      <p className="mt-2.5 leading-snug text-muted tabular-nums">
        {blockedCount > 0 ? `${blockedCount} ${strings.blockedOnMenu}` : strings.nothingBlocked}
      </p>
    </section>
  )
}
