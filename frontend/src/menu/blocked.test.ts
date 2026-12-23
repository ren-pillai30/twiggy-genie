import { expect, it } from 'vitest'
import type { Diet, MenuDish } from '../api/types'
import { STRINGS } from '../i18n/strings'
import { blockedLabels } from './blocked'

function blocked(dietType: string, reasons: string[], safe = false): MenuDish {
  return {
    id: 'd',
    name: 'Dish',
    price: 200,
    diet_type: dietType,
    is_jain: false,
    allergens: [],
    category: null,
    prep_time_min: 10,
    spice_level: 1,
    rating: 4,
    is_available: true,
    safe_for_user: safe,
    blocked_reasons: reasons,
    untrusted_vendor_description: null,
    vendor_text_redacted: false,
  }
}

it.each<[string, string[], Diet, string[]]>([
  ['nonveg', ['diet'], 'jain', ['Non-veg']],
  ['eggetarian', ['diet'], 'veg', ['Contains egg']],
  ['veg', ['diet'], 'jain', ['Not Jain-friendly']],
  ['veg', ['allergen:peanut', 'unavailable'], 'veg', ['Contains Peanuts']],
  ['nonveg', ['diet', 'allergen:tree_nut'], 'veg', ['Non-veg', 'Contains Tree nuts']],
])('labels a %s dish blocked by %j', (dietType, reasons, diet, labels) => {
  expect(blockedLabels(blocked(dietType, reasons), diet, STRINGS.english)).toEqual(labels)
})

it('is localized and stays silent for safe dishes', () => {
  expect(blockedLabels(blocked('veg', ['diet']), 'jain', STRINGS.hinglish)).toEqual(['Jain-friendly nahi'])
  expect(blockedLabels(blocked('veg', ['allergen:peanut']), 'veg', STRINGS.hinglish)).toEqual(['Isme Peanuts hai'])
  expect(blockedLabels(blocked('veg', ['unavailable'], true), 'veg', STRINGS.english)).toEqual([])
})
