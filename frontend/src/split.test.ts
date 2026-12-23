import { describe, expect, it } from 'vitest'
import type { GroupLine } from './api/types'
import { readPaymentShare, testPaymentPath } from './payment'
import { sharesByPerson } from './split'

function line(name: string, total: number): GroupLine {
  return { participant_name: name, dish_id: 'd', dish_name: 'Dosa', quantity: 1, line_total: total }
}

describe('sharesByPerson', () => {
  it('adds each person up in paise and merges spellings of one name', () => {
    const shares = sharesByPerson([line('Asha', 0.1), line('Ravi', 240), line(' asha ', 0.2)])
    expect(shares.map(({ name, amount }) => [name, amount])).toEqual([
      ['Asha', 0.3],
      ['Ravi', 240],
    ])
    expect(shares[0]?.items).toHaveLength(2)
  })
})

describe('payment share links', () => {
  it('round-trips the participant and exact amount', () => {
    const path = testPaymentPath('1a2b3c4d-0000', { name: 'Asha & Co', amount: 320.5 })
    expect(path).toBe('/pay/1a2b3c4d?participant=Asha+%26+Co&amount=320.50')
    expect(readPaymentShare(new URL(path, 'http://x').searchParams)).toEqual({ name: 'Asha & Co', amount: 320.5 })
  })

  it.each(['amount=5', 'participant=A&amount=-5', 'participant=A&amount=1e9', 'participant=A&amount=0', `participant=${'x'.repeat(41)}&amount=5`])(
    'ignores a malformed share: %s',
    (query) => expect(readPaymentShare(new URLSearchParams(query))).toBeNull(),
  )
})
