import type { Diet, MenuDish } from '../api/types'
import type { Strings } from '../i18n/strings'
import { allergenLabel } from '../profile'

const ALLERGEN_PREFIX = 'allergen:'

function dietReason(dish: MenuDish, diet: Diet | null, strings: Strings): string {
  if (dish.diet_type === 'nonveg') {
    return strings.blockedNonVeg
  }
  if (dish.diet_type === 'eggetarian') {
    return strings.blockedEgg
  }
  return diet === 'jain' ? strings.blockedNotJain : strings.blockedDiet
}

export function blockedLabels(dish: MenuDish, diet: Diet | null, strings: Strings): string[] {
  if (dish.safe_for_user) {
    return []
  }
  return dish.blocked_reasons.flatMap((reason) => {
    if (reason === 'diet') {
      return [dietReason(dish, diet, strings)]
    }
    if (reason.startsWith(ALLERGEN_PREFIX)) {
      const allergen = reason.slice(ALLERGEN_PREFIX.length)
      return [strings.blockedAllergen.replace('{allergen}', () => strings.allergenNames[allergen] ?? allergenLabel(allergen))]
    }
    return []
  })
}
