import type { Location } from 'react-router'

export const LOGIN_PATH = '/login'

export interface ReturnState {
  from: string
}

export function returnStateFor({ pathname, search, hash }: Location): ReturnState {
  return { from: `${pathname}${search}${hash}` }
}

export function returnPathFrom(state: unknown): string {
  if (typeof state !== 'object' || state === null || !('from' in state) || typeof state.from !== 'string') {
    return '/'
  }
  const { from } = state
  const internal = /^\/(?![/\\])/.test(from)
  const login = from.split(/[?#]/)[0] === LOGIN_PATH
  return internal && !login ? from : '/'
}
