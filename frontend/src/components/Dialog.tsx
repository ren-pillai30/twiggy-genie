import { useEffect, type ReactNode } from 'react'

interface DialogProps {
  title: string
  children: ReactNode
  onClose: () => void
  actions: ReactNode
}

export function Dialog({ title, children, onClose, actions }: DialogProps) {
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        onClose()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-[#282c3f]/50 p-4 sm:items-center">
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="dialog-title"
        className="w-full max-w-[520px] rounded-2xl bg-canvas p-6 shadow-[var(--shadow-card)]"
      >
        <h2 id="dialog-title" className="text-xl font-extrabold tracking-tight text-ink-strong">
          {title}
        </h2>
        <div className="mt-2 text-sm leading-relaxed text-muted">{children}</div>
        <div className="mt-6 grid grid-cols-2 gap-3">{actions}</div>
      </div>
    </div>
  )
}
