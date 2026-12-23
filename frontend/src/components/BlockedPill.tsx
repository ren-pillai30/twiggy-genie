import { useLanguage } from '../i18n/context'
import { ICONS } from './icons'
import { Icon } from './ui'

export function BlockedPill({ reasons }: { reasons: string[] }) {
  const { strings } = useLanguage()
  if (reasons.length === 0) {
    return null
  }
  return (
    <details className="mt-2 text-xs text-alert">
      <summary
        title={strings.blockedWhy}
        className="inline-flex max-w-full cursor-pointer list-none items-center gap-1.5 rounded-full bg-alert-soft px-2.5 py-1 font-bold [&::-webkit-details-marker]:hidden"
      >
        <Icon path={ICONS.shield} className="h-3.5 w-3.5" />
        <span className="min-w-0 break-words">
          {strings.blocked}: {reasons.join(', ')}
        </span>
      </summary>
      <p className="mt-1.5 font-medium leading-snug text-muted">{strings.blockedWhy}</p>
    </details>
  )
}
