import { createContext, useContext } from 'react'

export interface FavoritesValue {
  ids: ReadonlySet<string>
  ready: boolean
  toggle: (restaurantId: string) => Promise<void>
}

export const FavoritesContext = createContext<FavoritesValue>({
  ids: new Set(),
  ready: false,
  toggle: () => Promise.resolve(),
})

export function useFavorites(): FavoritesValue {
  return useContext(FavoritesContext)
}
