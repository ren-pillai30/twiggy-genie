import { useEffect, useLayoutEffect, useMemo, useState, type ReactNode } from 'react'
import { ThemeContext, type Theme, type ThemeValue } from './context'

const STORAGE_KEY = 'twiggy.theme'

function isTheme(value: unknown): value is Theme {
  return value === 'light' || value === 'dark'
}

function initialTheme(): Theme {
  const applied = document.documentElement.dataset['theme']
  return isTheme(applied) ? applied : 'light'
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<Theme>(initialTheme)

  useLayoutEffect(() => {
    const root = document.documentElement
    root.dataset['theme'] = theme
    const canvas = getComputedStyle(root).getPropertyValue('--color-canvas').trim()
    if (canvas) {
      document.querySelector('meta[name="theme-color"]')?.setAttribute('content', canvas)
    }
  }, [theme])

  useEffect(() => {
    const onStorage = (event: StorageEvent) => {
      if (event.key === STORAGE_KEY && isTheme(event.newValue)) {
        setTheme(event.newValue)
      }
    }
    window.addEventListener('storage', onStorage)
    return () => window.removeEventListener('storage', onStorage)
  }, [])

  const value = useMemo<ThemeValue>(
    () => ({
      theme,
      setTheme: (next) => {
        window.localStorage.setItem(STORAGE_KEY, next)
        setTheme(next)
      },
    }),
    [theme],
  )
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>
}
