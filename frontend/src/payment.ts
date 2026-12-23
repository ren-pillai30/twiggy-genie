const REFERENCE = /^[0-9a-f]{8}$/i
const AMOUNT = /^\d{1,7}(?:\.\d{1,2})?$/
const MAX_NAME_CHARS = 40

export interface PaymentShare {
  name: string
  amount: number
}

export function orderReference(orderId: string): string {
  return orderId.slice(0, 8)
}

export function testPaymentPath(orderId: string, share?: PaymentShare): string {
  const path = `/pay/${encodeURIComponent(orderReference(orderId))}`
  if (!share) {
    return path
  }
  const params = new URLSearchParams({ participant: share.name, amount: share.amount.toFixed(2) })
  return `${path}?${params.toString()}`
}

export function isOrderReference(value: string): boolean {
  return REFERENCE.test(value)
}

export function readPaymentShare(params: URLSearchParams): PaymentShare | null {
  const name = params.get('participant')?.trim() ?? ''
  const amount = params.get('amount') ?? ''
  if (!name || name.length > MAX_NAME_CHARS || !AMOUNT.test(amount) || Number(amount) <= 0) {
    return null
  }
  return { name, amount: Number(amount) }
}
