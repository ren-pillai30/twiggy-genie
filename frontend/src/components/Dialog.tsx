import { useId, useRef, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { useModalFocus } from '../hooks/useModalFocus'
import { useLanguage } from '../i18n/context'
import { ICONS } from './icons'
import { Icon } from './ui'

interface DialogProps {
  title: string
  children: ReactNode
  onClose: () => void
  actions?: ReactNode
}

export function Dialog({ title, children, onClose, actions }: DialogProps) {
  const { strings } = useLanguage()
  const titleId = useId()
  const panel = useRef<HTMLDivElement>(null)
  useModalFocus(panel, onClose)

  return createPortal(
    <div className="fixed inset-0 z-50 flex items-end justify-center sm:items-center sm:p-6">
      <div aria-hidden="true" onClick={onClose} className="animate-fade absolute inset-0 bg-scrim/60" />
      <div
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
        className="animate-sheet relative flex max-h-[88dvh] w-full flex-col rounded-t-2xl bg-canvas pb-[env(safe-area-inset-bottom)] shadow-[var(--shadow-card)] focus:outline-none sm:max-w-[520px] sm:rounded-2xl"
      >
        <header className="flex shrink-0 items-center justify-between gap-4 border-b border-line py-2 pl-5 pr-2">
          <h2 id={titleId} className="min-w-0 text-lg font-extrabold tracking-tight text-ink-strong">
            {title}
          </h2>
          <button
            type="button"
            aria-label={strings.close}
            onClick={onClose}
            className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full text-muted hover:bg-strip hover:text-ink"
          >
            <Icon path={ICONS.close} />
          </button>
        </header>
        <div className="min-h-0 overflow-y-auto overscroll-contain px-5 py-4 text-sm leading-relaxed text-muted">
          {children}
        </div>
        {actions && <div className="grid shrink-0 grid-cols-2 gap-3 border-t border-line p-4">{actions}</div>}
      </div>
    </div>,
    document.body,
  )
}
