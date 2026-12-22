import { useLanguage } from '../i18n/context'

const MAX_SPICE = 5

export function SpiceDots({ level }: { level: number }) {
  const { strings } = useLanguage()
  const label = `${strings.spice} ${level}/${MAX_SPICE}`
  return (
    <span className="flex items-center gap-1.5" title={label}>
      <span>{strings.spice}</span>
      <span role="img" aria-label={label} className="flex gap-0.5">
        {Array.from({ length: MAX_SPICE }, (_, index) => (
          <span key={index} className={`h-1.5 w-1.5 rounded-full ${index < level ? 'bg-alert' : 'bg-edge'}`} />
        ))}
      </span>
    </span>
  )
}
