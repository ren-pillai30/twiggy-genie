import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { ApiError, setUnauthorizedHandler } from '../api/client'
import { api } from '../api/endpoints'
import type { UserOut } from '../api/types'
import { AuthContext, profileInput, type AuthValue } from './context'

const STORAGE_KEY = 'twiggy.token'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() => window.sessionStorage.getItem(STORAGE_KEY))
  const [user, setUser] = useState<UserOut | null>(null)
  const [failedToken, setFailedToken] = useState<string | null>(null)
  const unreachable = token !== null && user === null && failedToken === token
  const loading = token !== null && user === null && !unreachable

  const logout = useCallback(() => {
    window.sessionStorage.removeItem(STORAGE_KEY)
    setToken(null)
    setUser(null)
  }, [])

  useEffect(() => {
    setUnauthorizedHandler(logout)
    return () => setUnauthorizedHandler(null)
  }, [logout])

  const adopt = useCallback(async (next: string, city: string | null = null) => {
    const saved = await api.me(next)
    const profile =
      city && city !== saved.city
        ? await api.updateProfile(next, { ...profileInput(saved), city }).catch(() => saved)
        : saved
    window.sessionStorage.setItem(STORAGE_KEY, next)
    setUser(profile)
    setToken(next)
  }, [])

  useEffect(() => {
    if (!token || user || failedToken === token) {
      return
    }
    let active = true
    api
      .me(token)
      .then((profile) => {
        if (active) {
          setUser(profile)
        }
      })
      .catch((error: unknown) => {
        if (!active) {
          return
        }
        if (error instanceof ApiError && error.status === 401) {
          logout()
        } else {
          setFailedToken(token)
        }
      })
    return () => {
      active = false
    }
  }, [token, user, failedToken, logout])

  const value = useMemo<AuthValue>(
    () => ({
      token,
      user,
      loading,
      unreachable,
      retry: () => setFailedToken(null),
      logout,
      login: async (email, password, city) => adopt((await api.login(email, password)).token, city),
      signup: async (input) => adopt((await api.signup(input)).token),
      continueAsGuest: async (preferences) => adopt((await api.guestToken(preferences)).token),
      updateProfile: async (input) => {
        if (token) {
          setUser(await api.updateProfile(token, input))
        }
      },
      refreshProfile: async () => {
        if (token) {
          setUser(await api.me(token))
        }
      },
    }),
    [token, user, loading, unreachable, logout, adopt],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
