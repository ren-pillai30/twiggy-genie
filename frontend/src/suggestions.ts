import type { WeatherMood } from './api/types'
import type { Strings } from './i18n/strings'

export type Meal = 'breakfast' | 'lunch' | 'snack' | 'dinner' | 'late'

const SUGGESTION_COUNT = 3
const IST_HOUR = new Intl.DateTimeFormat('en-GB', { hour: '2-digit', hourCycle: 'h23', timeZone: 'Asia/Kolkata' })

const MEAL_STARTS: readonly { from: number; meal: Meal }[] = [
  { from: 23, meal: 'late' },
  { from: 19, meal: 'dinner' },
  { from: 16, meal: 'snack' },
  { from: 11, meal: 'lunch' },
  { from: 5, meal: 'breakfast' },
]

const MEAL_TERMS: Record<Meal, readonly string[]> = {
  breakfast: ['Dosa', 'Idli', 'Vada'],
  lunch: ['Thali', 'Rice', 'Biryani'],
  snack: ['Chaat', 'Vada', 'Pav'],
  dinner: ['Paneer', 'Dal', 'Biryani'],
  late: ['Noodles', 'Rice', 'Pav'],
}

const MOOD_TERMS: Record<WeatherMood, readonly string[]> = {
  rainy: ['Vada'],
  hot: ['Salad'],
  cold: ['Khichdi'],
  pleasant: [],
}

export const MEAL_COPY = {
  breakfast: 'mealBreakfast',
  lunch: 'mealLunch',
  snack: 'mealSnack',
  dinner: 'mealDinner',
  late: 'mealLate',
} as const satisfies Record<Meal, keyof Strings>

export const MOOD_COPY = {
  rainy: 'weatherRainy',
  hot: 'weatherHot',
  cold: 'weatherCold',
  pleasant: 'weatherPleasant',
} as const satisfies Record<WeatherMood, keyof Strings>

export function mealAt(now: Date): Meal {
  const hour = Number(IST_HOUR.format(now))
  return MEAL_STARTS.find(({ from }) => hour >= from)?.meal ?? 'late'
}

export function suggestedTerms(meal: Meal, mood: WeatherMood | null): string[] {
  return [...new Set([...(mood ? MOOD_TERMS[mood] : []), ...MEAL_TERMS[meal]])].slice(0, SUGGESTION_COUNT)
}
