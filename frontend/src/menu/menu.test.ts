import { describe, expect, it } from 'vitest'
import type { MenuDish } from '../api/types'
import { spendLevel } from './budget'
import { groupByCategory } from './categories'
import { NO_FILTERS, selectDishes, topRatedIds } from './filters'

function dish(name: string, overrides: Partial<MenuDish> = {}): MenuDish {
  return {
    id: name,
    name,
    price: 200,
    diet_type: 'veg',
    is_jain: false,
    allergens: [],
    category: null,
    prep_time_min: 10,
    spice_level: 1,
    rating: 4,
    is_available: true,
    safe_for_user: true,
    blocked_reasons: [],
    untrusted_vendor_description: null,
    vendor_text_redacted: false,
    ...overrides,
  }
}

const names = (dishes: MenuDish[]) => dishes.map((item) => item.name)

describe('groupByCategory', () => {
  it('prefers the category sent by the server', () => {
    const [section] = groupByCategory([dish('Masala Dosa', { category: 'Chef picks' })])
    expect(section?.name).toBe('Chef picks')
  })

  it('groups variants of the same dish when no category is sent', () => {
    const groups = groupByCategory(
      ['Masala Dosa (Large)', 'Veg Thali (Coastal) (Combo)', 'Masala Dosa', 'Veg Thali (Coastal)'].map((name) => dish(name)),
    )
    expect(groups.map((group) => [group.name, names(group.dishes)])).toEqual([
      ['Masala Dosa', ['Masala Dosa (Large)', 'Masala Dosa']],
      ['Veg Thali', ['Veg Thali (Coastal) (Combo)', 'Veg Thali (Coastal)']],
    ])
  })
})

describe('selectDishes', () => {
  it('combines filters and never treats unknown spice as mild', () => {
    const dishes = [
      dish('Mild'),
      dish('Unknown', { spice_level: null }),
      dish('Hot', { spice_level: 5 }),
      dish('Pricey', { price: 250 }),
    ]
    expect(names(selectDishes(dishes, '', { ...NO_FILTERS, mild: true, budget: true }, 'price'))).toEqual(['Mild'])
  })

  it('requires vegetarian dishes for the Jain filter', () => {
    const dishes = [dish('Safe', { is_jain: true }), dish('Mislabelled', { is_jain: true, diet_type: 'nonveg' })]
    expect(names(selectDishes(dishes, '', { ...NO_FILTERS, jain: true }, 'rating'))).toEqual(['Safe'])
  })

  it('sorts unavailable dishes last', () => {
    const dishes = [dish('Gone', { price: 1, is_available: false }), dish('Here')]
    expect(names(selectDishes(dishes, '', NO_FILTERS, 'price'))).toEqual(['Here', 'Gone'])
  })
})

describe('topRatedIds', () => {
  it('tags at most three dishes above the rating floor', () => {
    const dishes = [4.9, 4.8, 4.7, 4.6, 3].map((rating) => dish(String(rating), { rating }))
    expect([...topRatedIds(dishes)]).toEqual(['4.9', '4.8', '4.7'])
  })
})

describe('spendLevel', () => {
  it('matches the server rule that only totals above the limit need approval', () => {
    expect([1599, 1600, 2000, 2001].map((total) => spendLevel(total, 2000))).toEqual(['ok', 'near', 'near', 'over'])
  })
})
