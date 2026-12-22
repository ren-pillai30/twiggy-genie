const REFERENCE = /^[0-9a-f]{8}$/i

export function orderReference(orderId: string): string {
  return orderId.slice(0, 8)
}

export function testPaymentPath(orderId: string): string {
  return `/pay/${encodeURIComponent(orderReference(orderId))}`
}

export function isOrderReference(value: string): boolean {
  return REFERENCE.test(value)
}
