import { useMemo, useState } from 'react'
import type { PreviewOrderResponse } from '../api/types'
import { clock, rupees } from '../format'
import { useLanguage } from '../i18n/context'
import { BouncingDotsLoader } from './BouncingDotsLoader'
import { DeliveryNoteField } from './DeliveryNoteField'
import { Button, Label } from './ui'

interface ConfirmationCardProps {
  preview: PreviewOrderResponse
  initialNote?: string
  onConfirm: (highValueAccepted: boolean, idempotencyKey: string, note?: string) => Promise<void>
  onDismiss: () => void
}

export function ConfirmationCard({ preview, initialNote = '', onConfirm, onDismiss }: ConfirmationCardProps) {
  const { strings } = useLanguage()
  const [accepted, setAccepted] = useState(false)
  const [note, setNote] = useState(initialNote)
  const [submitting, setSubmitting] = useState(false)
  const idempotencyKey = useMemo(() => crypto.randomUUID(), [])
  const blocked = preview.requires_high_value_ack && !accepted

  const confirm = async () => {
    setSubmitting(true)
    try {
      const text = note.trim()
      await onConfirm(preview.requires_high_value_ack && accepted, idempotencyKey, ...(text ? [text] : []))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <article className="overflow-hidden rounded-2xl border border-line bg-canvas text-ink" aria-labelledby="confirm-title">
      <div className="border-b border-line bg-brand-soft px-4 py-3">
        <Label>{preview.restaurant_name}</Label>
        <h3 id="confirm-title" className="mt-0.5 text-lg font-extrabold tracking-tight text-ink-strong">
          {strings.confirmTitle}
        </h3>
      </div>
      <ul className="divide-y divide-line px-4">
        {preview.items.map((item) => (
          <li key={item.dish_id} className="flex justify-between gap-3 py-2.5 text-sm text-ink">
            <span>
              <span className="font-bold text-muted tabular-nums">{item.quantity} ×</span> {item.name}
            </span>
            <span className="font-medium tabular-nums">{rupees(item.line_total)}</span>
          </li>
        ))}
      </ul>
      <dl className="space-y-1.5 border-t border-line px-4 py-3 text-sm">
        <div className="flex justify-between gap-4">
          <dt className="shrink-0 text-muted">{strings.deliverTo}</dt>
          <dd className="break-words text-right font-semibold text-ink-strong">
            {preview.delivery_address ?? strings.noAddress}
          </dd>
        </div>
        <div className="flex justify-between">
          <dt className="text-muted">{strings.eta}</dt>
          <dd className="font-bold text-ink-strong tabular-nums">
            {preview.eta_minutes} {strings.minutes}
          </dd>
        </div>
        <div className="flex justify-between text-base">
          <dt className="font-extrabold text-ink-strong">{strings.total}</dt>
          <dd className="font-extrabold text-ink-strong tabular-nums" data-testid="preview-total">
            {rupees(preview.total_amount)}
          </dd>
        </div>
        <div className="flex justify-between text-xs text-faint">
          <dt>{strings.expires}</dt>
          <dd className="tabular-nums">{clock(preview.expires_at)}</dd>
        </div>
      </dl>
      <DeliveryNoteField value={note} disabled={submitting} onChange={setNote} />
      {preview.requires_high_value_ack && (
        <div role="alert" className="mx-4 mb-3 rounded-xl border border-alert/40 bg-alert-soft p-3">
          <p className="text-sm font-bold text-alert">{strings.highValueWarning}</p>
          <label className="mt-3 flex cursor-pointer items-start gap-2 text-sm text-ink">
            <input
              type="checkbox"
              checked={accepted}
              onChange={(event) => setAccepted(event.target.checked)}
              className="mt-0.5 h-4 w-4 accent-[var(--color-brand)]"
            />
            <span>
              {strings.highValueAck} ({rupees(preview.total_amount)})
            </span>
          </label>
        </div>
      )}
      {submitting && <BouncingDotsLoader compact className="px-4 pb-4" />}
      <div className="flex gap-2 border-t border-line p-4">
        <Button className="flex-1 py-3" disabled={blocked || submitting} onClick={() => void confirm()}>
          {strings.confirm}
        </Button>
        <Button variant="outline" onClick={onDismiss} disabled={submitting}>
          {strings.dismiss}
        </Button>
      </div>
    </article>
  )
}
