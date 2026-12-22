import { useMemo, useState, type ReactNode } from 'react'
import { LanguageContext, type LanguageValue } from './context'
import { SPEECH_LOCALE, STRINGS, type Language } from './strings'

const STORAGE_KEY = 'twiggy.language'

function initialLanguage(): Language {
  return window.localStorage.getItem(STORAGE_KEY) === 'hinglish' ? 'hinglish' : 'english'
}

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [language, setLanguage] = useState<Language>(initialLanguage)
  const value = useMemo<LanguageValue>(
    () => ({
      language,
      strings: STRINGS[language],
      speechLocale: SPEECH_LOCALE[language],
      setLanguage: (next) => {
        window.localStorage.setItem(STORAGE_KEY, next)
        setLanguage(next)
      },
    }),
    [language],
  )
  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>
}
