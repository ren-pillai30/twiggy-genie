import { useMemo, useState, type ReactNode } from 'react'
import { LanguageContext, type LanguageValue } from './context'
import { LANGUAGE_KEY, storedLanguage } from './stored'
import { SPEECH_LOCALE, STRINGS, type Language } from './strings'

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [language, setLanguage] = useState<Language>(storedLanguage)
  const value = useMemo<LanguageValue>(
    () => ({
      language,
      strings: STRINGS[language],
      speechLocale: SPEECH_LOCALE[language],
      setLanguage: (next) => {
        window.localStorage.setItem(LANGUAGE_KEY, next)
        setLanguage(next)
      },
    }),
    [language],
  )
  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>
}
