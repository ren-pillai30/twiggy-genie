import { useState, type KeyboardEvent } from 'react'
import type { Preferences } from '../api/endpoints'
import type { Diet } from '../api/types'
import { Chip, Field, inputClass } from './ui'

const DIETS: { value: Diet; label: string }[] = [
  { value: 'veg', label: 'Veg' },
  { value: 'jain', label: 'Jain' },
  { value: 'eggetarian', label: 'Eggetarian' },
  { value: 'nonveg', label: 'Non-veg' },
]

export function PreferenceFields({
  value,
  onChange,
}: {
  value: Preferences
  onChange: (next: Preferences) => void
}) {
  const [allergen, setAllergen] = useState('')

  const addAllergen = () => {
    const term = allergen.trim().toLowerCase()
    if (term && !value.allergens.includes(term) && value.allergens.length < 20) {
      onChange({ ...value, allergens: [...value.allergens, term] })
    }
    setAllergen('')
  }

  const onKey = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'Enter' || event.key === ',') {
      event.preventDefault()
      addAllergen()
    }
  }

  return (
    <div className="space-y-4">
      <fieldset>
        <legend className="mb-2 text-xs font-semibold text-muted">Diet</legend>
        <div className="flex flex-wrap gap-2">
          {DIETS.map((diet) => (
            <Chip key={diet.value} active={value.diet === diet.value} onClick={() => onChange({ ...value, diet: diet.value })}>
              {diet.label}
            </Chip>
          ))}
        </div>
      </fieldset>
      <Field label="Allergies">
        <input
          className={inputClass}
          value={allergen}
          maxLength={40}
          placeholder="peanut, dairy, gluten…"
          onChange={(event) => setAllergen(event.target.value)}
          onKeyDown={onKey}
          onBlur={addAllergen}
        />
      </Field>
      {value.allergens.length > 0 && (
        <ul className="flex flex-wrap gap-2">
          {value.allergens.map((item) => (
            <li key={item}>
              <button
                type="button"
                className="rounded-full bg-strip px-3 py-1 text-xs font-semibold text-ink hover:bg-line"
                onClick={() => onChange({ ...value, allergens: value.allergens.filter((term) => term !== item) })}
                aria-label={`Remove ${item}`}
              >
                {item} ×
              </button>
            </li>
          ))}
        </ul>
      )}
      <Field label="Delivery address">
        <input
          className={inputClass}
          value={value.address ?? ''}
          maxLength={300}
          autoComplete="street-address"
          placeholder="Flat, street, area"
          onChange={(event) => onChange({ ...value, address: event.target.value || null })}
        />
      </Field>
      <div className="grid grid-cols-2 gap-3">
        <Field label="City">
          <input
            className={inputClass}
            value={value.city ?? ''}
            maxLength={80}
            onChange={(event) => onChange({ ...value, city: event.target.value || null })}
          />
        </Field>
        <Field label="Budget (₹)">
          <input
            className={inputClass}
            type="number"
            min={0}
            max={100000}
            inputMode="numeric"
            value={value.budget ?? ''}
            onChange={(event) =>
              onChange({ ...value, budget: event.target.value === '' ? null : Math.max(0, Number(event.target.value)) })
            }
          />
        </Field>
      </div>
    </div>
  )
}
