import { useCallback, useState } from 'react'
import { api } from '../api/endpoints'
import { useLoaded } from '../hooks/useLoaded'
import { useLanguage } from '../i18n/context'
import { MEAL_COPY, MOOD_COPY, mealAt, suggestedTerms } from '../suggestions'
import { Chip } from './ui'

interface SuggestionBannerProps {
  token: string
  city: string | null
  onPick: (term: string) => void
}

export function SuggestionBanner({ token, city, onPick }: SuggestionBannerProps) {
  const { strings } = useLanguage()
  const [meal] = useState(() => mealAt(new Date()))
  const load = useCallback((signal: AbortSignal) => api.weather(token, signal), [token])
  const report = useLoaded(city ?? '', load)
  const weather = report?.weather ?? null

  return (
    <section
      aria-label={strings.suggestionsFor}
      className="mt-4 flex flex-col gap-3 rounded-2xl bg-brand-soft px-4 py-3.5 sm:flex-row sm:items-center sm:justify-between"
    >
      <div className="min-w-0">
        <p className="flex flex-wrap items-baseline gap-x-2 text-[15px] font-extrabold text-ink-strong">
          {strings[MEAL_COPY[meal]]}
          {weather && (
            <span className="whitespace-nowrap text-[13px] font-bold text-badge tabular-nums">
              {Math.round(weather.temperature_c)}°C{report?.city ? ` · ${report.city}` : ''}
            </span>
          )}
        </p>
        <p className="mt-0.5 text-sm text-muted">{weather ? strings[MOOD_COPY[weather.mood]] : strings.mealHint}</p>
      </div>
      <div className="flex flex-wrap gap-2">
        {suggestedTerms(meal, weather?.mood ?? null).map((term) => (
          <Chip key={term} active={false} onClick={() => onPick(term)}>
            {term}
          </Chip>
        ))}
      </div>
    </section>
  )
}
