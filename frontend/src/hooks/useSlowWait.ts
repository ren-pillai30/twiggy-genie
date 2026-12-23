import { useEffect, useState } from 'react'

const SLOW_AFTER_MS = 4500

export function useSlowWait(): boolean {
  const [slow, setSlow] = useState(false)

  useEffect(() => {
    const timer = window.setTimeout(() => setSlow(true), SLOW_AFTER_MS)
    return () => window.clearTimeout(timer)
  }, [])

  return slow
}
