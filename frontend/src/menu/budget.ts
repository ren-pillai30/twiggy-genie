export const HIGH_VALUE_LIMIT = 2000
const NEAR_RATIO = 0.8

export type SpendLevel = 'ok' | 'near' | 'over'

export function spendLevel(total: number, limit: number): SpendLevel {
  if (total > limit) {
    return 'over'
  }
  return total >= limit * NEAR_RATIO ? 'near' : 'ok'
}
