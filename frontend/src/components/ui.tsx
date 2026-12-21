import type { ButtonHTMLAttributes, ReactNode } from 'react'

type Variant = 'solid' | 'outline' | 'ghost'

const VARIANTS: Record<Variant, string> = {
  solid: 'bg-paper text-ink hover:bg-white disabled:bg-strong disabled:text-faint',
  outline: 'border border-strong text-paper hover:border-paper disabled:text-faint disabled:border-line',
  ghost: 'text-dim hover:text-paper disabled:text-faint',
}

export function Button({
  variant = 'solid',
  className = '',
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return (
    <button
      type="button"
      className={`inline-flex items-center justify-center gap-2 px-3 py-2 text-sm font-medium tracking-wide transition-colors disabled:cursor-not-allowed ${VARIANTS[variant]} ${className}`}
      {...props}
    />
  )
}

export function Eyebrow({ children }: { children: ReactNode }) {
  return <p className="font-mono text-[11px] uppercase tracking-[0.2em] text-faint">{children}</p>
}

export function PaneHeader({ index, title, aside }: { index: string; title: string; aside?: ReactNode }) {
  return (
    <header className="flex items-end justify-between gap-4 border-b border-line px-5 pb-3 pt-5">
      <div>
        <Eyebrow>{index}</Eyebrow>
        <h2 className="font-serif text-2xl italic leading-tight">{title}</h2>
      </div>
      {aside}
    </header>
  )
}

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="font-mono text-[11px] uppercase tracking-[0.18em] text-dim">{label}</span>
      {children}
    </label>
  )
}

export const inputClass =
  'w-full border border-line bg-panel px-3 py-2 text-sm text-paper placeholder:text-faint focus:border-paper focus:outline-none'
