import { useLanguage } from '../i18n/context'
import { MAX_NOTE_CHARS, hasPreset, togglePreset } from '../deliveryNote'
import { Chip, Field, inputClass } from './ui'

interface DeliveryNoteFieldProps {
  value: string
  disabled: boolean
  onChange: (value: string) => void
}

export function DeliveryNoteField({ value, disabled, onChange }: DeliveryNoteFieldProps) {
  const { strings } = useLanguage()
  return (
    <div className="space-y-2.5 border-t border-line px-4 py-3">
      <Field label={strings.deliveryNoteOptional}>
        <input
          className={inputClass}
          value={value}
          maxLength={MAX_NOTE_CHARS}
          disabled={disabled}
          placeholder={strings.deliveryNoteHint}
          onChange={(event) => onChange(event.target.value)}
        />
      </Field>
      <div className="flex flex-wrap gap-2">
        {strings.deliveryPresets.map((preset) => {
          const active = hasPreset(value, preset)
          const next = togglePreset(value, preset)
          return (
            <Chip
              key={preset}
              active={active}
              disabled={disabled || next.length > MAX_NOTE_CHARS}
              className="disabled:opacity-50"
              onClick={() => onChange(next)}
            >
              {preset}
            </Chip>
          )
        })}
      </div>
    </div>
  )
}

export function DeliveryNote({ note }: { note: string | null | undefined }) {
  const { strings } = useLanguage()
  if (!note) {
    return null
  }
  return (
    <p className="break-words rounded-xl bg-strip px-3.5 py-2.5 text-sm text-ink">
      <span className="font-bold text-muted">{strings.deliveryNote}:</span> {note}
    </p>
  )
}
