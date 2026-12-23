import type { MenuDish } from '../api/types'
import { categoryName } from './categories'

export type MenuSort = 'recommended' | 'price' | 'prep' | 'rating'
export type MenuFilterKey = 'veg' | 'jain' | 'mild' | 'budget' | 'rated'
export type MenuFilters = Record<MenuFilterKey, boolean>

export const NO_FILTERS: MenuFilters = { veg: false, jain: false, mild: false, budget: false, rated: false }

const MILD_MAX_SPICE = 2
const BUDGET_BELOW = 250
const MIN_RATING = 4.2
const TOP_RATED_COUNT = 3
const PREP_MINUTES_PER_STAR = 60

const PREDICATES: Record<MenuFilterKey, (dish: MenuDish) => boolean> = {
  veg: (dish) => dish.diet_type === 'veg',
  jain: (dish) => dish.diet_type === 'veg' && dish.is_jain,
  mild: (dish) => dish.spice_level !== null && dish.spice_level <= MILD_MAX_SPICE,
  budget: (dish) => dish.price < BUDGET_BELOW,
  rated: (dish) => (dish.rating ?? 0) >= MIN_RATING,
}

function isOrderable(dish: MenuDish): boolean {
  return dish.is_available && dish.safe_for_user
}

function recommendation(dish: MenuDish): number {
  return (dish.rating ?? 0) - (dish.prep_time_min ?? 0) / PREP_MINUTES_PER_STAR
}

const COMPARATORS: Record<MenuSort, (a: MenuDish, b: MenuDish) => number> = {
  recommended: (a, b) => recommendation(b) - recommendation(a),
  price: (a, b) => a.price - b.price,
  prep: (a, b) => (a.prep_time_min ?? Number.MAX_VALUE) - (b.prep_time_min ?? Number.MAX_VALUE),
  rating: (a, b) => (b.rating ?? 0) - (a.rating ?? 0),
}

function matchesTerm(dish: MenuDish, term: string): boolean {
  return [dish.name, categoryName(dish), dish.untrusted_vendor_description ?? ''].some((text) =>
    text.toLowerCase().includes(term),
  )
}

export function selectDishes(
  dishes: readonly MenuDish[],
  search: string,
  filters: MenuFilters,
  sort: MenuSort,
): MenuDish[] {
  const term = search.trim().toLowerCase()
  const active = (Object.keys(PREDICATES) as MenuFilterKey[]).filter((key) => filters[key])
  return dishes
    .filter((dish) => active.every((key) => PREDICATES[key](dish)) && (!term || matchesTerm(dish, term)))
    .sort((a, b) => Number(isOrderable(b)) - Number(isOrderable(a)) || COMPARATORS[sort](a, b))
}

export function topRatedIds(dishes: readonly MenuDish[]): Set<string> {
  return new Set(
    dishes
      .filter((dish) => isOrderable(dish) && PREDICATES.rated(dish))
      .sort(COMPARATORS.rating)
      .slice(0, TOP_RATED_COUNT)
      .map((dish) => dish.id),
  )
}
