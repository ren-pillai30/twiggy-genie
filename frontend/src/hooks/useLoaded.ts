import { useEffect, useState } from 'react'

export function useLoaded<T>(key: string, load: (signal: AbortSignal) => Promise<T>): T | null {
  const [loaded, setLoaded] = useState<{ key: string; value: T } | null>(null)

  useEffect(() => {
    const abort = new AbortController()
    load(abort.signal)
      .then((value) => {
        if (!abort.signal.aborted) {
          setLoaded({ key, value })
        }
      })
      .catch(() => undefined)
    return () => abort.abort()
  }, [key, load])

  return loaded?.key === key ? loaded.value : null
}
