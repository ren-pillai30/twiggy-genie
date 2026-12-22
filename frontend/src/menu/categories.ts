import type { MenuDish } from '../api/types'

export interface MenuSectionData {
  id: string
  name: string
  dishes: MenuDish[]
}

const VARIANT_SUFFIX = /\s*\([^()]*\)/g

export function categoryName(dish: MenuDish): string {
  return dish.category?.trim() || dish.name.replace(VARIANT_SUFFIX, '').trim() || dish.name
}

function sectionId(name: string): string {
  return `menu-${encodeURIComponent(name.toLowerCase())}`
}

export function groupByCategory(dishes: readonly MenuDish[]): MenuSectionData[] {
  const sections = new Map<string, MenuDish[]>()
  for (const dish of dishes) {
    const name = categoryName(dish)
    const section = sections.get(name)
    if (section) {
      section.push(dish)
    } else {
      sections.set(name, [dish])
    }
  }
  return [...sections].map(([name, items]) => ({ id: sectionId(name), name, dishes: items }))
}
