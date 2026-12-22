import { afterEach, expect, it, vi } from 'vitest'
import { request, setUnauthorizedHandler } from './client'

afterEach(() => {
  setUnauthorizedHandler(null)
  vi.unstubAllGlobals()
})

it('ends the session only when a token is rejected', async () => {
  const handler = vi.fn()
  setUnauthorizedHandler(handler)
  vi.stubGlobal('fetch', () => Promise.resolve(new Response('{}', { status: 401 })))
  await expect(request('/api/auth/login')).rejects.toThrow()
  expect(handler).not.toHaveBeenCalled()
  await expect(request('/api/cart', { token: 'expired' })).rejects.toThrow()
  expect(handler).toHaveBeenCalledOnce()
})
