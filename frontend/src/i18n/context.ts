import { createContext, useContext } from 'react'
import type { Language, Strings } from './strings'

export interface LanguageValue {
  language: Language
  strings: Strings
  speechLocale: string
  setLanguage: (language: Language) => void
}

export const LanguageContext = createContext<LanguageValue | null>(null)

export function useLanguage(): LanguageValue {
  const value = useContext(LanguageContext)
  if (!value) {
    throw new Error('useLanguage must be used inside LanguageProvider')
  }
  return value
}
