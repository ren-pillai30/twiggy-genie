import { createContext, useContext } from 'react'
import type { Preferences, SignupInput } from '../api/endpoints'
import type { UserOut } from '../api/types'

export interface AuthValue {
  token: string | null
  user: UserOut | null
  loading: boolean
  unreachable: boolean
  retry: () => void
  login: (email: string, password: string, city?: string | null) => Promise<void>
  signup: (input: SignupInput) => Promise<void>
  continueAsGuest: (preferences: Preferences) => Promise<void>
  updateProfile: (input: ProfileInput) => Promise<void>
  refreshProfile: () => Promise<void>
  logout: () => void
}

export type ProfileInput = Preferences & { name: string | null }

export function profileInput(user: UserOut): ProfileInput {
  return {
    name: user.name,
    diet: user.diet,
    allergens: user.allergens,
    city: user.city,
    address: user.address,
    budget: user.budget,
  }
}

export const AuthContext = createContext<AuthValue | null>(null)

export function useAuth(): AuthValue {
  const value = useContext(AuthContext)
  if (!value) {
    throw new Error('useAuth must be used inside AuthProvider')
  }
  return value
}
