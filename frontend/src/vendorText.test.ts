import { describe, expect, it } from 'vitest'
import { displayVendorText } from './vendorText'

describe('displayVendorText', () => {
  it('drops redaction markers and keeps the benign text', () => {
    expect(displayVendorText('Desserts favourites in Pune, cooked fresh. [removed]')).toBe(
      'Desserts favourites in Pune, cooked fresh.',
    )
  })

  it('returns null when nothing readable is left', () => {
    expect(displayVendorText('[removed]')).toBeNull()
    expect(displayVendorText(null)).toBeNull()
  })
})
