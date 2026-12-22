import { useEffect, useState } from 'react'
import type { ChatEntry } from '../state/genie'

const VISIBLE_MS = 5000

export function Toast({ notice }: { notice: ChatEntry | null }) {
  const [dismissed, setDismissed] = useState<string | null>(null)
  const id = notice?.id ?? null

  useEffect(() => {
    if (!id) {
      return
    }
    const timer = window.setTimeout(() => setDismissed(id), VISIBLE_MS)
    return () => window.clearTimeout(timer)
  }, [id])

  if (!notice || dismissed === notice.id) {
    return null
  }

  const error = notice.tone === 'error'
  return (
    <div className="pointer-events-none fixed inset-x-0 top-[calc(var(--header-h)+0.75rem)] z-[60] flex justify-center px-4">
      <div
        role={error ? 'alert' : 'status'}
        className={`pointer-events-auto flex max-w-[560px] items-center gap-4 rounded-xl px-4 py-3 text-sm font-semibold text-white shadow-[var(--shadow-card)] ${
          error ? 'bg-alert' : 'bg-ink-strong'
        }`}
      >
        <span>{notice.text}</span>
        <button
          type="button"
          onClick={() => setDismissed(notice.id)}
          className="shrink-0 text-xs font-extrabold uppercase tracking-wide opacity-80 hover:opacity-100"
        >
          OK
        </button>
      </div>
    </div>
  )
}
