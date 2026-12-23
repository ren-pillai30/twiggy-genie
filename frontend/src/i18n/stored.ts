import type { Language } from './strings'

export const LANGUAGE_KEY = 'twiggy.language'

export function storedLanguage(): Language {
  return window.localStorage.getItem(LANGUAGE_KEY) === 'hinglish' ? 'hinglish' : 'english'
}
