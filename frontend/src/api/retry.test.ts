import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { request } from './client'

beforeEach(() => vi.useFakeTimers())
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

const offline = () => Promise.reject(new TypeError('Failed to fetch'))

it('never repeats a request that changes something', async () => {
  const fetcher = vi.fn(offline)
  vi.stubGlobal('fetch', fetcher)
  await expect(request('/api/orders', { method: 'POST', body: {} })).rejects.toThrow(TypeError)
  expect(fetcher).toHaveBeenCalledOnce()
})

it.each([401, 404, 429, 500])('does not retry a %i answer', async (status) => {
  const fetcher = vi.fn(() => Promise.resolve(new Response('{}', { status })))
  vi.stubGlobal('fetch', fetcher)
  await expect(request('/api/cart')).rejects.toMatchObject({ status })
  expect(fetcher).toHaveBeenCalledOnce()
})

it('stops waiting when the request is aborted', async () => {
  const fetcher = vi.fn(offline)
  vi.stubGlobal('fetch', fetcher)
  const abort = new AbortController()
  const outcome = expect(request('/api/cart', { signal: abort.signal })).rejects.toMatchObject({ name: 'AbortError' })
  await vi.advanceTimersByTimeAsync(100)
  abort.abort()
  await outcome
  await vi.advanceTimersByTimeAsync(60_000)
  expect(fetcher).toHaveBeenCalledOnce()
})

it('gives up after a bounded number of tries', async () => {
  const fetcher = vi.fn(offline)
  vi.stubGlobal('fetch', fetcher)
  const outcome = expect(request('/api/cart')).rejects.toThrow(TypeError)
  await vi.advanceTimersByTimeAsync(60_000)
  await outcome
  expect(fetcher).toHaveBeenCalledTimes(7)
})
