import { useState } from 'react'

interface StageLabelProps {
  text: string
  stage?: string
  className?: string
}

export function StageLabel({ text, stage = text, className = '' }: StageLabelProps) {
  const [shown, setShown] = useState({ text, stage, changes: 0 })
  const [leaving, setLeaving] = useState<string | null>(null)

  if (stage !== shown.stage) {
    setLeaving(shown.text)
    setShown({ text, stage, changes: shown.changes + 1 })
  }

  return (
    <span className={`relative ${className}`}>
      <span key={shown.changes} className={`inline-block ${shown.changes > 0 ? 'animate-stage-in' : ''}`}>
        {text}
      </span>
      {leaving !== null && (
        <span
          key={`leaving-${shown.changes}`}
          aria-hidden="true"
          onAnimationEnd={() => setLeaving(null)}
          className="animate-stage-out pointer-events-none absolute inset-y-0 left-0 whitespace-nowrap"
        >
          {leaving}
        </span>
      )}
    </span>
  )
}
