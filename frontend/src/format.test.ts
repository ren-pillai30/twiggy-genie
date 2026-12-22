import { describe, expect, it } from 'vitest'
import { closedLabel, twelveHour } from './format'

describe('opening time labels', () => {
  it('formats 24-hour times as 12-hour', () => {
    expect(twelveHour('10:00')).toBe('10:00 AM')
    expect(twelveHour('18:00')).toBe('6:00 PM')
    expect(twelveHour('00:30')).toBe('12:30 AM')
    expect(twelveHour('12:00')).toBe('12:00 PM')
  })

  it('explains why a restaurant is closed', () => {
    expect(closedLabel('10:00', 'Opens at', 'Closed')).toBe('Opens at 10:00 AM')
    expect(closedLabel(null, 'Opens at', 'Closed')).toBe('Closed')
  })
})
