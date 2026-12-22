import type { OrderStatus } from './api/types'

const RUPEE = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 2,
  minimumFractionDigits: 0,
})

const TIME = new Intl.DateTimeFormat('en-IN', { hour: '2-digit', minute: '2-digit' })

const DATE_TIME = new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeStyle: 'short' })

export function rupees(amount: number): string {
  return RUPEE.format(amount)
}

export function clock(iso: string): string {
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? '' : TIME.format(date)
}

export function dateTime(iso: string): string {
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? '' : DATE_TIME.format(date)
}

export function twelveHour(hhmm: string): string {
  const match = /^(\d{1,2}):(\d{2})$/.exec(hhmm)
  if (!match) {
    return hhmm
  }
  const hours = Number(match[1])
  const suffix = hours >= 12 ? 'PM' : 'AM'
  return `${hours % 12 || 12}:${match[2]} ${suffix}`
}

export function closedLabel(opensAt: string | null, opensAtLabel: string, closedText: string): string {
  return opensAt ? `${opensAtLabel} ${twelveHour(opensAt)}` : closedText
}

export function statusLabel(status: string): string {
  return status
    .toLowerCase()
    .split('_')
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(' ')
}

export function isInProgress(status: OrderStatus): boolean {
  return status !== 'DELIVERED' && status !== 'CANCELLED'
}

export function compactJson(value: unknown): string {
  try {
    return JSON.stringify(value)
  } catch {
    return ''
  }
}
