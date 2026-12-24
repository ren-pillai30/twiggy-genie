import type { ButtonHTMLAttributes, ReactNode } from 'react'

type Variant = 'primary' | 'outline' | 'ghost' | 'add'

const VARIANTS: Record<Variant, string> = {
  primary:
    'rounded-xl bg-brand px-4 py-2.5 text-on-brand hover:bg-brand-deep disabled:bg-edge disabled:text-white',
  outline:
    'rounded-xl border border-edge bg-canvas px-4 py-2.5 text-ink hover:border-ink disabled:border-line disabled:text-faint',
  ghost: 'rounded-lg px-3 py-2 text-muted hover:text-badge disabled:text-faint',
  add: 'rounded-lg border border-line bg-canvas px-6 py-2 font-extrabold uppercase text-veg-ink shadow-[var(--shadow-add)] hover:bg-strip disabled:text-faint disabled:shadow-none',
}

export function Button({
  variant = 'primary',
  className = '',
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return (
    <button
      type="button"
      className={`inline-flex items-center justify-center gap-2 whitespace-nowrap text-sm font-bold transition-[color,background-color,border-color,transform] duration-150 ease-[var(--ease-snap)] active:scale-[0.97] disabled:cursor-not-allowed disabled:active:scale-100 ${VARIANTS[variant]} ${className}`}
      {...props}
    />
  )
}

export function Chip({
  active,
  className = '',
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { active: boolean }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      className={`focus-inset inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border px-3.5 py-2 text-sm font-medium transition-[color,background-color,border-color,transform] duration-[120ms] ease-[var(--ease-snap)] active:scale-95 ${
        active
          ? 'border-ink bg-strip text-ink-strong'
          : 'border-edge bg-canvas text-ink hover:border-muted'
      } ${className}`}
      {...props}
    />
  )
}

export function Label({ children }: { children: ReactNode }) {
  return <p className="text-xs font-bold uppercase tracking-wider text-faint">{children}</p>
}

export function SectionTitle({ title, aside }: { title: string; aside?: ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-4">
      <h2 className="text-xl font-extrabold tracking-tight text-ink-strong">{title}</h2>
      {aside}
    </div>
  )
}

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="text-xs font-semibold text-muted">{label}</span>
      {children}
    </label>
  )
}

export const inputClass =
  'w-full rounded-xl border border-edge bg-canvas px-3.5 py-2.5 text-base text-ink placeholder:text-faint focus:border-badge focus:outline-none focus:ring-1 focus:ring-badge sm:text-sm'

export function DietMark({ dietType }: { dietType: string }) {
  const veg = dietType === 'veg'
  const egg = dietType === 'eggetarian'
  const tone = veg ? 'border-veg' : egg ? 'border-brand' : 'border-alert'
  const dot = veg ? 'bg-veg' : egg ? 'bg-brand' : 'bg-alert'
  const label = veg ? 'Veg' : egg ? 'Contains egg' : 'Non-veg'
  return (
    <span
      role="img"
      aria-label={label}
      title={label}
      className={`inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-[3px] border-[1.5px] bg-canvas ${tone}`}
    >
      <span className={`h-2 w-2 rounded-full ${dot}`} />
    </span>
  )
}

export function StarIcon({ className = '' }: { className?: string }) {
  return (
    <span
      aria-hidden="true"
      className={`inline-flex h-[18px] w-[18px] items-center justify-center rounded-full bg-veg ${className}`}
    >
      <svg viewBox="0 0 20 20" className="h-2.5 w-2.5 fill-white">
        <path d="M10 1.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8L10 14.9l-5.2 2.7 1-5.8L1.5 7.7l5.9-.9z" />
      </svg>
    </span>
  )
}

export function Icon({ path, className = 'h-5 w-5' }: { path: string; className?: string }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      className={`shrink-0 stroke-current ${/\bfill-/.test(className) ? '' : 'fill-none'} ${className}`}
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={path} />
    </svg>
  )
}

export function Notice({ tone, children }: { tone: 'error' | 'normal'; children: ReactNode }) {
  return (
    <p
      role={tone === 'error' ? 'alert' : 'status'}
      className={`rounded-xl px-3.5 py-2.5 text-sm font-medium ${
        tone === 'error' ? 'bg-alert-soft text-alert' : 'bg-strip text-muted'
      }`}
    >
      {children}
    </p>
  )
}
