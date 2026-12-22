import type { Diet, UserOut } from './api/types'

export const DIET_LABELS: Record<Diet, string> = {
  veg: 'Veg',
  jain: 'Jain',
  eggetarian: 'Eggetarian',
  nonveg: 'Non-veg',
}

export function allergenLabel(allergen: string): string {
  return allergen.replaceAll('_', ' ')
}

export function profileSummary(user: UserOut): string {
  const allergens = user.allergens.length > 0 ? ` · no ${user.allergens.map(allergenLabel).join(', ')}` : ''
  return `${DIET_LABELS[user.diet]}${allergens}`
}
