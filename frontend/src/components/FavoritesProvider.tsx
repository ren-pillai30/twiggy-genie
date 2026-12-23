import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { api } from '../api/endpoints'
import { FavoritesContext, type FavoritesValue } from '../favorites'

interface FavoritesProviderProps {
  token: string
  revision?: number
  onError: (error: unknown) => void
  children: ReactNode
}

function withFavorite(ids: ReadonlySet<string>, id: string, saved: boolean): Set<string> {
  const next = new Set(ids)
  if (saved) {
    next.add(id)
  } else {
    next.delete(id)
  }
  return next
}

export function FavoritesProvider({ token, revision = 0, onError, children }: FavoritesProviderProps) {
  const [ids, setIds] = useState<ReadonlySet<string>>(new Set())
  const [ready, setReady] = useState(false)
  const pending = useRef(new Set<string>())

  useEffect(() => {
    const abort = new AbortController()
    api
      .favorites(token, abort.signal)
      .then((response) => setIds(new Set(response.favorites.map((item) => item.restaurant_id))))
      .catch(() => undefined)
      .finally(() => {
        if (!abort.signal.aborted) {
          setReady(true)
        }
      })
    return () => abort.abort()
  }, [token, revision])

  const toggle = useCallback(
    async (id: string) => {
      if (pending.current.has(id)) {
        return
      }
      const saved = !ids.has(id)
      pending.current.add(id)
      setIds((current) => withFavorite(current, id, saved))
      try {
        await api.setFavorite(token, id, saved)
      } catch (error) {
        setIds((current) => withFavorite(current, id, !saved))
        onError(error)
      } finally {
        pending.current.delete(id)
      }
    },
    [token, ids, onError],
  )

  const value = useMemo<FavoritesValue>(() => ({ ids, ready, toggle }), [ids, ready, toggle])
  return <FavoritesContext.Provider value={value}>{children}</FavoritesContext.Provider>
}
