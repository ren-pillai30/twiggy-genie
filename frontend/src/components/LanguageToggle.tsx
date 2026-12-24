import { useLanguage } from '../i18n/context'
import type { Language } from '../i18n/strings'

const OPTIONS: { value: Language; label: string; short: string }[] = [
  { value: 'english', label: 'English', short: 'EN' },
  { value: 'hinglish', label: 'Hinglish', short: 'HI' },
]

export function LanguageToggle({ compact = false, className = '' }: { compact?: boolean; className?: string }) {
  const { language, setLanguage } = useLanguage()
  return (
    <div
      role="group"
      aria-label="Language"
      className={`inline-flex shrink-0 items-center rounded-full border border-edge bg-strip p-0.5 ${className}`}
    >
      {OPTIONS.map(({ value, label, short }) => {
        const active = value === language
        return (
          <button
            key={value}
            type="button"
            aria-pressed={active}
            aria-label={compact ? `${short}: ${label}` : label}
            title={label}
            onClick={() => setLanguage(value)}
            className={`h-8 rounded-full px-3 text-[13px] font-bold transition-colors ${
              active ? 'bg-brand text-on-brand' : 'text-muted hover:text-ink'
            }`}
          >
            {compact ? short : label}
          </button>
        )
      })}
    </div>
  )
}
