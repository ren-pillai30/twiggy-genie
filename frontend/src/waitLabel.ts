const MINUTE = 60
const HOUR = 3600

export function waitLabel(seconds: number): string {
  if (seconds < 2 * MINUTE) {
    return `${Math.ceil(seconds)} s`
  }
  return seconds < 2 * HOUR ? `${Math.ceil(seconds / MINUTE)} min` : `${Math.ceil(seconds / HOUR)} h`
}
