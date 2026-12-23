export const MAX_NOTE_CHARS = 200

function parts(note: string): string[] {
  return note
    .split(',')
    .map((part) => part.trim())
    .filter(Boolean)
}

export function hasPreset(note: string, preset: string): boolean {
  return parts(note).includes(preset)
}

export function togglePreset(note: string, preset: string): string {
  const current = parts(note)
  const next = current.includes(preset) ? current.filter((part) => part !== preset) : [...current, preset]
  return next.join(', ')
}
