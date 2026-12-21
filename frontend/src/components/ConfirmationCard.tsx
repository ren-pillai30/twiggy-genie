import { useMemo, useState } from 'react'
import type { PreviewOrderResponse } from '../api/types'
import { clock, rupees } from '../format'
import { useLanguage } from '../i18n/context'
import { Button, Eyebrow } from './ui'

interface ConfirmationCardProps {
  preview: PreviewOrderResponse
  onConfirm: (highValueAccepted: boolean, idempotencyKey: string) => Promise<void>
  onDismiss: () => void
}

export function ConfirmationCard({ preview, onConfirm, onDismiss }: ConfirmationCardProps) {
  const { strings } = useLanguage()
  const [accepted, setAccepted] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const idempotencyKey = useMemo(() => crypto.randomUUID(), [])
  const blocked = preview.requires_high_value_ack && !accepted

  const confirm = async () => {
    setSubmitting(true)
    try {
      await onConfirm(preview.requires_high_value_ack && accepted, idempotencyKey)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <article className="border border-paper bg-raised" aria-labelledby="confirm-title">
      <div className="border-b border-line px-4 py-3">
        <Eyebrow>{preview.restaurant_name}</Eyebrow>
        <h3 id="confirm-title" className="font-serif text-xl italic">
          {strings.confirmTitle}
        </h3>
      </div>
      <ul className="divide-y divide-line px-4">
        {preview.items.map((item) => (
          <li key={item.dish_id} className="flex justify-between gap-3 py-2 text-sm">
            <span>
              <span className="font-mono text-dim">{item.quantity}×</span> {item.name}
            </span>
            <span className="font-mono">{rupees(item.line_total)}</span>
          </li>
        ))}
      </ul>
      <dl className="space-y-1 border-t border-line px-4 py-3 text-sm">
        <div className="flex justify-between">
          <dt className="text-dim">{strings.eta}</dt>
          <dd className="font-mono">
            {preview.eta_minutes} {strings.minutes}
          </dd>
        </div>
        <div className="flex justify-between text-base">
          <dt className="font-serif italic">{strings.total}</dt>
          <dd className="font-mono font-semibold" data-testid="preview-total">
            {rupees(preview.total_amount)}
          </dd>
        </div>
        <div className="flex justify-between text-xs text-faint">
          <dt>{strings.expires}</dt>
          <dd className="font-mono">{clock(preview.expires_at)}</dd>
        </div>
      </dl>
      {preview.requires_high_value_ack && (
        <div role="alert" className="mx-4 mb-3 border-2 border-paper p-3">
          <p className="text-sm font-semibold uppercase tracking-wide">⚠ {strings.highValueWarning}</p>
          <label className="mt-3 flex cursor-pointer items-start gap-2 text-sm">
            <input
              type="checkbox"
              checked={accepted}
              onChange={(event) => setAccepted(event.target.checked)}
              className="mt-0.5 h-4 w-4 accent-[var(--color-paper)]"
            />
            <span>
              {strings.highValueAck} ({rupees(preview.total_amount)})
            </span>
          </label>
        </div>
      )}
      <div className="flex gap-2 border-t border-line p-4">
        <Button className="flex-1" disabled={blocked || submitting} onClick={() => void confirm()}>
          {strings.confirm}
        </Button>
        <Button variant="outline" onClick={onDismiss} disabled={submitting}>
          {strings.dismiss}
        </Button>
      </div>
    </article>
  )
}
