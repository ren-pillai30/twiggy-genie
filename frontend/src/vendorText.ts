const REDACTION = '[removed]'

export function displayVendorText(text: string | null): string | null {
  if (!text) {
    return null
  }
  const visible = text.split(REDACTION).join(' ').replace(/\s+/g, ' ').trim()
  return visible || null
}
