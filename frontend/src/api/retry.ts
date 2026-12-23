const RETRY_DELAYS_MS = [500, 1500, 3000, 6000, 12000, 20000] as const
const GATEWAY_STATUSES = new Set([502, 503, 504])

function pause(ms: number, signal: AbortSignal | null | undefined): Promise<void> {
  return new Promise((resolve, reject) => {
    const stop = () => {
      window.clearTimeout(timer)
      reject(new DOMException('Aborted', 'AbortError'))
    }
    const timer = window.setTimeout(() => {
      signal?.removeEventListener('abort', stop)
      resolve()
    }, ms)
    if (signal?.aborted) {
      stop()
    }
    signal?.addEventListener('abort', stop, { once: true })
  })
}

export async function fetchThroughRestart(url: string, init: RequestInit): Promise<Response> {
  for (const delay of RETRY_DELAYS_MS) {
    try {
      const response = await fetch(url, init)
      if (!GATEWAY_STATUSES.has(response.status)) {
        return response
      }
    } catch (error) {
      if (!(error instanceof TypeError)) {
        throw error
      }
    }
    await pause(delay, init.signal)
  }
  return fetch(url, init)
}
