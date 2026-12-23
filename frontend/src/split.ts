import type { GroupLine } from './api/types'

export interface PersonShare {
  name: string
  items: GroupLine[]
  amount: number
}

const PAISE = 100

function normalized(name: string): string {
  return name.trim().replace(/\s+/g, ' ')
}

export function sharesByPerson(lines: readonly GroupLine[]): PersonShare[] {
  const people = new Map<string, { name: string; items: GroupLine[]; paise: number }>()
  for (const line of lines) {
    const name = normalized(line.participant_name)
    const key = name.toLowerCase()
    const person = people.get(key) ?? { name, items: [], paise: 0 }
    person.items.push(line)
    person.paise += Math.round(line.line_total * PAISE)
    people.set(key, person)
  }
  return [...people.values()].map(({ name, items, paise }) => ({ name, items, amount: paise / PAISE }))
}
