import { ICONS } from './icons'
import { Icon } from './ui'

interface FeatureCardProps {
  title: string
  subtitle: string
  badge: string
  icon: string
  onClick: () => void
}

export function FeatureCard({ title, subtitle, badge, icon, onClick }: FeatureCardProps) {
  return (
    <button
      type="button"
      aria-label={title}
      onClick={onClick}
      className="lift group relative flex w-full flex-col items-start overflow-hidden rounded-3xl bg-canvas p-5 text-left shadow-[var(--shadow-card)] focus-visible:outline-white sm:p-6 md:min-h-56"
    >
      <span className="text-lg font-extrabold uppercase leading-tight tracking-tight text-ink-strong lg:text-[22px]">
        {title}
      </span>
      <span className="mt-1.5 text-balance text-[15px] font-medium text-muted">{subtitle}</span>
      <span className="mt-3 rounded-lg bg-brand-soft px-2.5 py-1 text-xs font-extrabold uppercase tracking-wide text-badge">
        {badge}
      </span>
      <span className="mt-auto flex items-end justify-between max-md:absolute max-md:bottom-4 max-md:right-5 md:w-full md:pt-5">
        <span className="flex h-11 w-11 items-center justify-center rounded-full bg-hero text-white transition-transform duration-150 group-hover:translate-x-1">
          <Icon path={ICONS.send} />
        </span>
        <Icon path={icon} className="-mb-8 -mr-6 h-28 w-28 text-brand-soft max-md:hidden" />
      </span>
    </button>
  )
}
